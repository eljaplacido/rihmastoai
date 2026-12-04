"""FR-DEV3-AC-2, FR-DEV3-AC-3 and FR-DEV3-AC-8: another machine read over the person's own ssh, read-only, with the
probe on stdin and its parameters as data; a machine that does not answer said honestly, never as 0; a reading
imported by hand. The ssh here is a fake that runs the probe on this computer against a fake home, or does not
answer; nothing connects anywhere."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from devlive_fakes import REMOTE_CWD, Down, ProbeHere, event, lines, machine, remote_home  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from swarm_fixture import now_utc, stamp  # noqa: E402

from kernel import devlive, devlive_reading, devlive_remote, devlive_store, devlive_view  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402


class RemoteTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        devlive.clear_cache()
        self.p = self.new(title="Shop")
        machine(self.factory)
        self.home = remote_home(self.tmp / "remote-home")

    def ledgers(self) -> dict:
        return {p.pid: len(p.ledger().records()) for p in self.factory.projects()}

    def test_FR_DEV3_AC_2_read_now_runs_the_constant_argv_with_the_probe_on_stdin_and_stores_the_events(self):
        with self.assertRaises(DecisionRefused):                                     # reading off: never pulled
            devlive_remote.pull(self.factory, "build-server", runner=ProbeHere(self.home))
        devlive_reading.set_reading(self.factory, "build-server", on=True, person="Aino", persona="it")
        odd = '/srv/x"; import os; os.system("touch PWNED") #$(touch PWNED2)'
        devlive_reading.map_folder(self.p, machine="build-server", path=odd, person="Aino", persona="it")
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.home.rglob("*") if p.is_file()}
        run = ProbeHere(self.home)
        got = devlive_remote.pull(self.factory, "build-server", runner=run, force=True)
        self.assertEqual((got["verdict"], got["accepted"] > 0), ("ok", True), got)
        cmd = run.calls[0]["cmd"]
        for opt in ("BatchMode=yes", "ConnectTimeout=10", "StrictHostKeyChecking=yes", "UpdateHostKeys=no",
                    "ControlMaster=no", "ControlPath=none", "ForwardAgent=no", "ForwardX11=no",
                    "ClearAllForwardings=yes", "PermitLocalCommand=no"):
            self.assertIn(opt, cmd, opt)
        self.assertEqual(cmd[cmd.index("--") + 1:], ["dev@build-server.example.com", "python3 -I -"])
        stdin = run.calls[0]["stdin"].decode()
        self.assertEqual(stdin.count("PARAMS_JSON = "), 1)                           # the one line, replaced once
        params = json.loads(json.loads(stdin.split("PARAMS_JSON = ", 1)[1].split("\n", 1)[0]))
        self.assertIn(odd, params["folders"])                                       # the folder came as text
        self.assertFalse((self.home / "PWNED").exists() or (self.home / "PWNED2").exists())   # nothing ran
        self.assertEqual({p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.home.rglob("*") if p.is_file()},
                         before)                                                    # the fake home is untouched
        kept = devlive_store.read(self.factory, "build-server")
        self.assertEqual({r["source"] for r in kept}, {"ssh"})
        self.assertIn("test.ran", {r["event"] for r in kept})
        self.assertEqual(devlive.machine_state(self.factory, "build-server")["level"], "pulled")
        for bad in ("-oProxyCommand=x", "build server", "a;b"):                     # never an option or a command
            with self.assertRaises((DecisionRefused, ValueError)):
                devlive_remote.pull(self.factory, bad, runner=run)

    def test_FR_DEV3_AC_3_a_machine_that_does_not_answer_says_why_the_fix_and_a_drafted_ask_never_zero(self):
        devlive_reading.set_reading(self.factory, "build-server", on=True, person="Aino", persona="it")
        devlive_remote.pull(self.factory, "build-server", runner=ProbeHere(self.home), force=True)
        before = self.ledgers()
        cases = {"timeout": (b"ssh: connect to host build-server.example.com port 22: Connection timed out", 255),
                 "key": (b"dev@build-server.example.com: Permission denied (publickey).", 255),
                 "host": (b"Host key verification failed.", 255),
                 "python": (b"bash: python3: command not found", 127)}
        verdicts = {}
        for name, (err, code) in cases.items():
            got = devlive_remote.pull(self.factory, "build-server", runner=Down(err, code), force=True)
            verdicts[name] = got["verdict"]
            self.assertNotEqual(got["verdict"], "ok", name)
            self.assertTrue(got["fix"], name)
            self.assertIn("build-server", got["draft"]["text"] if isinstance(got.get("draft"), dict) else str(got))
            self.assertNotIn("example.com", json.dumps(got), name)                  # no address said back
            state = devlive.machine_state(self.factory, "build-server")
            self.assertEqual((state["level"], state["word"]), ("unreachable", "Can't reach"), name)
            self.assertTrue(state["fix"])
        self.assertEqual(verdicts["python"], "no_python")
        self.assertEqual(len(set(verdicts.values())), 4, verdicts)
        self.assertEqual(self.ledgers(), before)                                    # nothing recorded
        kept = devlive_store.read(self.factory, "build-server")
        self.assertTrue(kept)                                                       # earlier events kept, their times
        devlive.clear_cache()
        view = devlive_view.project_view(self.p)
        self.assertIsNone(view["figures"]["uncommitted"])                           # not measured, never 0
        # after 30 minutes a reading that came is "Last seen ..."
        later = time.time() + 31 * 60
        devlive_remote._keep(self.factory, "build-server", {"verdict": "ok", "epoch": later - 31 * 60, "at": "x"})
        state = devlive.machine_state(self.factory, "build-server", now=later)
        self.assertEqual(state["level"], "stale")
        self.assertTrue(state["word"].startswith("Last seen"))
        # an output over the cap is kept up to the cap and said partial
        out = lines([event(stamp(now_utc()), session="s-cap")]) + b'{"partial": true}' + b"\n"
        got = devlive_remote.parse(out, name="build-server", person="Aino", now=time.time(), words_kept="summary")
        self.assertEqual((got["partial"], len(got["records"])), (True, 1))
        self.assertIn("partial", devlive_remote.said("build-server", {"verdict": "ok", "partial": True}))

    def test_FR_DEV3_AC_8_a_reading_imported_by_hand_is_checked_kept_and_recorded_with_counts_only(self):
        machine(self.factory, "laptop", reach="hand")
        printed = ProbeHere(self.home)(["probe"], devlive_remote.script({"since": None}), 60)[1]
        bad = {"v": 1, "id": "bad", "at": "yesterday", "event": "other", "agent": {"harness": "codex", "session": "s"}}
        body = printed + json.dumps(bad).encode() + b"\n"
        with self.assertRaises(DecisionRefused):
            devlive_remote.import_lines(self.factory, "laptop", body, person="Aino", persona="business_owner")
        got = devlive_remote.import_lines(self.factory, "laptop", body, person="Aino", persona="developer")
        n = len(printed.splitlines())
        self.assertEqual(got["accepted"], n)
        self.assertEqual(got["refused"], [{"line": n + 1, "why": "at is an ISO-8601 time with its zone (2026-12-02T10:41:07Z)"}])
        from kernel.learn import factory_project

        logged = factory_project(self.factory).ledger().of_kind(devlive_remote.IMPORTED)[-1]["event"]["payload"]
        self.assertEqual(logged["machine"], "laptop")
        self.assertEqual(logged["events"], n)
        self.assertNotIn(REMOTE_CWD, json.dumps(logged))                            # counts only
        state = devlive.machine_state(self.factory, "laptop")
        self.assertEqual(state["level"], "imported")
        with mock.patch("time.time", return_value=time.time() + 2 * 86400):
            devlive.clear_cache()
            self.assertEqual(devlive.machine_state(self.factory, "laptop")["level"], "stale")
