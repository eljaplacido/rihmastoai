"""Unit tests for local multi-cloud loopback emulators (`kernel/cloud_emulators.py`, FR-FLC1)."""

import http.server
import io
import json
import os
import threading
import unittest
from contextlib import redirect_stdout
from unittest import mock

from kernel import cli, cloud_emulators as emu
from kernel.roads import DockerCLI


class _FakeDocker:
    def __init__(self, *, available: bool = True, running: set[str] | None = None) -> None:
        self._available = available
        self.running: set[str] = set(running or set())
        self.calls: list[list[str]] = []

    def cli(self) -> DockerCLI:
        cli_obj = DockerCLI(runner=self._run)
        cli_obj.available = lambda: self._available  # type: ignore[method-assign]
        return cli_obj

    def _run(self, argv: list[str], _timeout: float) -> tuple[int, str, str]:
        self.calls.append(list(argv))
        sub = argv[1] if len(argv) > 1 else ""
        if sub == "info":
            return 0, "29.8.2", ""
        if sub == "inspect":
            name = argv[-1]
            if name in self.running:
                return 0, "running", ""
            return 1, "", "Error: No such object"
        if sub == "run":
            name = argv[argv.index("--name") + 1]
            self.running.add(name)
            return 0, "cid123", ""
        if sub == "rm":
            name = argv[-1]
            self.running.discard(name)
            return 0, name, ""
        return 0, "", ""


class CloudEmulatorsTests(unittest.TestCase):
    def test_FR_FLC1_AC_1_loopback_specs_and_status_reflect_listeners(self) -> None:
        docker = _FakeDocker(running={"rihmasto-floci-aws"})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(emu.ENV_MODE, None)
            snap = emu.status(docker=docker.cli(), probe=lambda url: url.endswith(":4566"))
        self.assertTrue(snap["docker_available"])
        self.assertEqual(snap["active"], ["aws"])
        for p in emu.PROVIDERS:
            row = snap["providers"][p]
            self.assertEqual(row["host"], "127.0.0.1")
            self.assertIn(row["port"], (4566, 4577, 4588))
        self.assertTrue(snap["providers"]["aws"]["listening"])
        self.assertFalse(snap["providers"]["gcp"]["running"])

    def test_FR_FLC1_AC_2_sdk_env_covers_aws_azure_and_gcp_without_real_tokens(self) -> None:
        fake_env = {emu.ENV_MODE: "force"}
        out = emu.env_for(environ=fake_env, probe=lambda _url: False)
        self.assertEqual(out["AWS_ENDPOINT_URL"], "http://127.0.0.1:4566")
        self.assertEqual(out["AWS_ACCESS_KEY_ID"], "test")
        self.assertEqual(out["AZURE_STORAGE_ENDPOINT"], "http://127.0.0.1:4577")
        self.assertEqual(out["AZURE_KEYVAULT_ENDPOINT"], "http://127.0.0.1:4577")
        self.assertEqual(out["STORAGE_EMULATOR_HOST"], "http://127.0.0.1:4588")
        self.assertEqual(out["PUBSUB_EMULATOR_HOST"], "http://127.0.0.1:4588")
        self.assertEqual(emu.env_for(environ={emu.ENV_MODE: "off"}, probe=lambda _u: True), {})

    def test_FR_FLC1_AC_3_start_stop_binds_loopback_ports_and_refuses_without_docker(self) -> None:
        missing_docker = _FakeDocker(available=False)
        with self.assertRaises(emu.EmulatorRefused):
            emu.start(["aws"], docker=missing_docker.cli())

        fake = _FakeDocker(available=True)
        started = emu.start(["aws", "gcp"], docker=fake.cli(),
                            probe=lambda url: any(c in fake.running and emu.SPECS[p].url() == url
                                                  for p, c in (("aws", "rihmasto-floci-aws"),
                                                               ("gcp", "rihmasto-floci-gcp"))))
        self.assertEqual(started["started"], ["aws", "gcp"])
        run_cmds = [c for c in fake.calls if len(c) > 1 and c[1] == "run"]
        self.assertEqual(len(run_cmds), 2)
        self.assertIn("127.0.0.1:4566:4566", run_cmds[0])
        self.assertIn("127.0.0.1:4588:4588", run_cmds[1])

        stopped = emu.stop(["aws", "gcp"], docker=fake.cli(), probe=lambda _u: False)
        self.assertEqual(stopped["stopped"], ["aws", "gcp"])
        self.assertEqual(stopped["active"], [])

    def test_FR_FLC1_AC_4_infer_providers_and_cli_status_and_live_http_probe(self) -> None:
        class _Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_args: object) -> None:
                return

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            inferred = emu.infer_providers(
                integrations=[{"kind": "s3"}, {"kind": "azure_blob"}, {"kind": "gcs"}],
                roads={"prod": {"kind": "aws-ecs"}},
            )
            self.assertEqual(inferred, ["aws", "azure", "gcp"])
            spec = emu.EmulatorSpec("aws", "test", "img", "ENV", port, port, "ctr")
            with mock.patch.dict(emu.SPECS, {"aws": spec}):
                env = emu.env_for(["aws"], running_only=True, environ={})
            self.assertEqual(env["AWS_ENDPOINT_URL"], f"http://127.0.0.1:{port}")
        finally:
            srv.shutdown()
            srv.server_close()

        fake = _FakeDocker(available=False)
        buf = io.StringIO()
        with mock.patch.object(emu, "DockerCLI", return_value=fake.cli()), redirect_stdout(buf):
            rc = cli.main(["emulators", "status"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertIn("aws", parsed["providers"])


if __name__ == "__main__":
    unittest.main()
