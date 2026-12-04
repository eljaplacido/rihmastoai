"""FR-DEV4-AC-7: the probe (kernel/devprobe.py), one file and the standard library only, gives the same events when it
prints, posts with a relay token, and runs through the ssh pull's stdin transport, against a fake home in a temp
folder. Nothing connects anywhere but a test server on this computer."""

from __future__ import annotations

import ast
import http.server
import json
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from devlive_fakes import ProbeHere, remote_home  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import devlive_remote, devprobe, local_agents  # noqa: E402

PROBE = Path(devprobe.__file__)
LATER = ("removeprefix", "removesuffix", "datetime.UTC", "zoneinfo", "tomllib", "functools.cache",
         "itertools.pairwise", "pairwise", "cache")


def _events(out: bytes) -> list[dict]:
    rows = [json.loads(line) for line in out.decode().splitlines() if line.strip()]
    return sorted((r for r in rows if "v" in r), key=lambda r: r["id"])


class _Catch(http.server.BaseHTTPRequestHandler):
    got: list = []
    status = 200

    def do_POST(self):  # noqa: N802 - the http.server name
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        type(self).got.append({"body": body, "token": self.headers.get("X-Rihmasto-Token"),
                               "type": self.headers.get("Content-Type")})
        if type(self).status == 302:
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:9/elsewhere")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"accepted": 1}')

    def log_message(self, *args):
        return None


class ProbeTest(FactoryTestCase):
    def run_probe(self, home: Path, *argv: str, env: dict | None = None) -> subprocess.CompletedProcess:
        e = {k: v for k, v in os.environ.items() if k not in ("HOME", "USERPROFILE", "APPDATA")}
        e.update(HOME=str(home), USERPROFILE=str(home), APPDATA=str(home / "AppData"), **(env or {}))
        return subprocess.run([sys.executable, "-I", str(PROBE), *argv], capture_output=True, env=e, timeout=60,
                              cwd=str(home), check=False)

    def test_FR_DEV4_AC_7_the_probe_parses_as_python_3_8_and_uses_no_later_names(self):
        text = PROBE.read_text(encoding="utf-8")
        tree = ast.parse(text, feature_version=(3, 8))
        used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        used |= {f"{n.value.id}.{n.attr}" for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                 and isinstance(n.value, ast.Name)}
        used |= {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        used |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        for name in LATER:
            self.assertNotIn(name, used, name)
        imported = {a.name.split(".")[0] for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Import) for a in n.names}
        imported |= {n.module.split(".")[0] for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom) and n.module}
        self.assertFalse({m for m in imported if m not in sys.stdlib_module_names and m != "__future__"}, imported)
        self.assertNotIn("kernel", imported)                                   # one file: nothing of Rihmasto's
        self.assertEqual(devprobe.SECRET_LIKE.pattern, local_agents._SECRET_LIKE.pattern)   # the readers' own
        self.assertEqual(devprobe.clean("key " + "sk-" + "abcdefghijklmnop1234 here"), "key [redacted] here")
        self.assertEqual(devprobe.test_kind("python -m pytest -q tests"), "pytest")
        self.assertEqual(devprobe.test_counts("== 41 passed, 2 failed in 3.1s =="), {"passed": 41, "failed": 2})

    def test_FR_DEV4_AC_7_print_post_and_the_ssh_transport_give_the_same_events(self):
        home = remote_home(self.tmp / "other-home")
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in home.rglob("*") if p.is_file()}
        printed = self.run_probe(home, "--print", "--since-hours", "48")
        self.assertEqual(printed.returncode, 0, printed.stderr)
        by_print = _events(printed.stdout)
        self.assertTrue(by_print)
        self.assertIn("test.ran", {e["event"] for e in by_print})
        # through the pull's transport: the probe on stdin, its parameters as data
        run = ProbeHere(home)
        params = {"since": devprobe.stamp(devprobe.time.time() - 48 * 3600)}
        code, out, err = run(["ssh"], devlive_remote.script(params), 60)
        self.assertEqual(code, 0, err)
        self.assertEqual(_events(out), by_print)
        # posted to a test cockpit with the token from the named environment variable only
        _Catch.got, _Catch.status = [], 200
        srv = http.server.HTTPServer(("127.0.0.1", 0), _Catch)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        url = f"http://127.0.0.1:{srv.server_port}/i/v1/events"
        posted = self.run_probe(home, "--post", url, "--token-env", "RIHMA_TEST_RELAY", "--once", "--since-hours", "48",
                                env={"RIHMA_TEST_RELAY": "dr_testtoken"})
        self.assertEqual(posted.returncode, 0, posted.stderr)
        self.assertEqual(_Catch.got[0]["token"], "dr_testtoken")
        self.assertEqual(_Catch.got[0]["type"], "application/x-ndjson")
        self.assertEqual(_events(_Catch.got[0]["body"]), by_print)
        self.assertNotIn(b"dr_testtoken", _Catch.got[0]["body"])
        # the token is read from the environment only: without it nothing is posted
        missing = self.run_probe(home, "--post", url, "--token-env", "RIHMA_TEST_NONE", "--once")
        self.assertEqual(missing.returncode, 2)
        self.assertEqual(len(_Catch.got), 1)
        # every file of the fake home is as it was, bytes and modification time
        self.assertEqual({p: (p.read_bytes(), p.stat().st_mtime_ns) for p in home.rglob("*") if p.is_file()}, before)

    def test_FR_DEV4_AC_7_a_folder_written_from_home_is_read_and_a_token_in_a_line_is_redacted(self):
        home = self.tmp / "other-home"
        repo = home / "src" / "shop"
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True, capture_output=True)
        (repo / "cart.py").write_bytes(b"print(1)" + bytes([10]))
        with mock.patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home)}):
            got = devprobe.git_events(["~/src/shop"])          # as an scp-style origin names it (host:~/src/shop)
        self.assertEqual(len(got), 1, got)
        self.assertEqual(Path(got[0]["where"]["cwd"]), repo)    # the event names the folder as it is
        self.assertEqual(got[0]["what"]["git"]["changed"]["untracked"], 1)
        token = "dr_0ZpDJh5yI-aFqSQDzYvp_qtvHbdsox97jo90oe7"
        for line in (f"RIHMA_RELAY_TOKEN={token} python devprobe.py --post https://x.example.com/i/v1/events",
                     f"curl -H 'X-Rihmasto-Token: {token}' --data-binary @e.jsonl", f"echo {token}"):
            self.assertNotIn(token[:12], devprobe.clean(line, 60), line)
            self.assertNotIn(token[:12], local_agents._clean_text(line, 140), line)
        kept = "Edit kernel/is_valid_order_payload_helper.py in db_migration_0002_orders_table"
        self.assertEqual(devprobe.clean(kept, 140), kept)        # a snake_case name is not a token

    def test_FR_DEV4_AC_7_post_goes_to_https_or_this_computer_only_and_never_follows_a_redirect(self):
        self.assertTrue(devprobe.post_url_ok("https://cockpit.example.com/i/v1/events"))
        self.assertTrue(devprobe.post_url_ok("http://127.0.0.1:8787/i/v1/events"))
        self.assertFalse(devprobe.post_url_ok("http://cockpit.example.com/i/v1/events"))
        self.assertFalse(devprobe.post_url_ok("file:///etc/passwd"))
        self.assertEqual(devprobe.post("http://cockpit.example.com/i/v1/events", "dr_x", [])[0], 0)
        _Catch.got, _Catch.status = [], 302
        srv = http.server.HTTPServer(("127.0.0.1", 0), _Catch)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        status, _ = devprobe.post(f"http://127.0.0.1:{srv.server_port}/i/v1/events", "dr_x", [{"v": 1}])
        self.assertEqual(status, 302)                                          # said, not followed
        self.assertEqual(len(_Catch.got), 1)


if __name__ == "__main__":
    unittest.main()
