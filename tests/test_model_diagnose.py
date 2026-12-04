"""Rihma fixes a failing model endpoint (FR-MDL1-AC-11, AC-12): kernel/model_diagnose.py reads a failed Test's error
against a real local HTTP server (the standard library's, no network) and says the cause, the steps and the corrected
value; Models setup keeps it; Ask Rihma proposes the fix, signed, and the Test again. A key never appears."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from factory_fakes import FactoryTestCase, isolated_routing  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import model_diagnose, model_status, models_setup  # noqa: E402
from kernel.assistant import ask  # noqa: E402

KEY_ENV = "RIHMA_TEST_MODEL_KEY"
FAKE_KEY = "sk-fake-" + "0123456789abcdef" * 2          # a made-up key, set only for these tests
MODELS = ["llama-3.1-8b-instruct", "qwen2.5-coder-7b"]
REPLY = {"choices": [{"message": {"role": "assistant", "content": "ok"}}]}


class Provider(BaseHTTPRequestHandler):
    """An OpenAI-compatible endpoint under /v1 that knows two models; /v1/limited is rate limited; /bad-key refuses
    the key and echoes it (as some providers do); /page is a web page; everything else is 404."""

    def log_message(self, *args: object) -> None:
        pass

    def _send(self, code: int, body: object, kind: str = "application/json") -> None:
        data = (json.dumps(body) if not isinstance(body, str) else body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/v1/models":
            self._send(200, {"data": [{"id": m} for m in MODELS]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        size = int(self.headers.get("Content-Length") or 0)
        model = json.loads(self.rfile.read(size) or b"{}").get("model")
        if self.path == "/v1/chat/completions":
            if model in MODELS:
                self._send(200, REPLY)
            else:
                self._send(404, {"error": {"message": f"The model `{model}` does not exist", "code": "model_not_found"}})
        elif self.path == "/v1/limited/chat/completions":
            self._send(429, {"error": "slow down"})
        elif self.path == "/bad-key/v1/chat/completions":
            self._send(401, {"error": f"invalid api key {self.headers.get('Authorization')}"})
        elif self.path == "/page/v1/chat/completions":
            self._send(200, "<!doctype html><html><body>Welcome</body></html>", "text/html")
        else:
            self._send(404, {"error": "not found"})


def closed_port() -> int:
    """A port on this machine where nothing listens any more: the one a server just let go of."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    port = server.server_address[1]
    server.server_close()
    return port


class ProviderCase:
    def start_provider(self, case: unittest.TestCase, tmp: Path) -> str:
        isolated_routing(case, tmp)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        case.addCleanup(lambda: (server.shutdown(), server.server_close()))
        os.environ[KEY_ENV] = FAKE_KEY
        case.addCleanup(lambda: os.environ.pop(KEY_ENV, None))
        return f"http://127.0.0.1:{server.server_address[1]}"

    def point(self, factory: object, base_url: str, model: str) -> None:
        models_setup.set_role(factory, "analyst", base_url=base_url, model=model, person="Ilkka", persona="it",
                              key_env=KEY_ENV)


class ModelDiagnoseTest(FactoryTestCase, ProviderCase):
    def setUp(self) -> None:
        super().setUp()
        self.base = self.start_provider(self, self.tmp)

    def cause(self, base_url: str, model: str = MODELS[0]) -> dict:
        self.point(self.factory, base_url, model)
        got = models_setup.probe_role("analyst")
        self.assertFalse(got["ok"], got)
        self.assertNotIn(FAKE_KEY, json.dumps(got))                         # never the key, wherever it is said
        return got["diagnosis"]

    def test_FR_MDL1_AC_11_each_failure_is_said_with_its_cause_its_steps_and_the_corrected_value(self):
        self.point(self.factory, self.base + "/v1", MODELS[0])
        ok = models_setup.probe_role("analyst")
        self.assertTrue(ok["ok"], ok)
        self.assertNotIn("diagnosis", ok)
        d = self.cause(self.base)                                            # the /v1 segment is missing
        self.assertEqual((d["cause"], d["proposal"]), ("wrong_path", {"base_url": self.base + "/v1"}))
        d = self.cause(self.base + "/v1", "llama3.1-8b")                     # a near model name: the list is read
        self.assertEqual((d["cause"], d["proposal"]), ("model_not_found", {"model": "llama-3.1-8b-instruct"}))
        self.assertIn("qwen2.5-coder-7b", d["said"])
        d = self.cause(self.base + "/v1/limited")
        self.assertEqual((d["cause"], d["retry"]), ("rate_limited", True))
        d = self.cause(self.base + "/bad-key/v1")                            # the provider echoes the key back
        self.assertEqual(d["cause"], "unauthorized")
        d = self.cause(self.base + "/page/v1")
        self.assertEqual(d["cause"], "not_openai")
        d = self.cause(f"http://127.0.0.1:{closed_port()}/v1")                 # nothing listens on this machine
        self.assertEqual((d["cause"], d["retry"]), ("local_not_running", True))
        self.assertTrue(any("Start it" in s for s in d["fix"]), d["fix"])
        os.environ.pop(KEY_ENV)
        d = self.cause(self.base + "/v1")
        self.assertEqual(d["cause"], "key_missing")

    def test_FR_MDL1_AC_11_the_rules_read_errors_without_a_server_and_never_say_a_key(self):
        where = {"url": "https://api.example.com/v1/chat/completions", "model": "m", "local": False}
        d = model_diagnose.diagnose({"ok": False, "error": "HTTP 403: error code: 1010"}, where)
        self.assertEqual((d["cause"], d["retry"]), ("blocked_user_agent", True))
        d = model_diagnose.diagnose({"ok": False, "error": "HTTP 502: bad gateway"}, where)
        self.assertEqual(d["cause"], "provider_down")
        d = model_diagnose.diagnose({"ok": False, "error": "could not reach api.example.com: [Errno 11001] "
                                     "getaddrinfo failed"}, where)
        self.assertEqual(d["cause"], "host_unknown")
        d = model_diagnose.diagnose({"ok": False, "error": f"HTTP 401: bad key {FAKE_KEY}"}, where, secret=FAKE_KEY)
        self.assertNotIn(FAKE_KEY, json.dumps(d))
        doubled = dict(where, url="https://api.example.com/v1/chat/completions/chat/completions")
        d = model_diagnose.diagnose({"ok": False, "error": "HTTP 404: not found"}, doubled)
        self.assertEqual(d["proposal"], {"base_url": "https://api.example.com/v1"})
        self.assertIsNone(model_diagnose.diagnose({"ok": True}, where))

    def test_FR_MDL1_AC_11_models_setup_keeps_the_diagnosis_and_says_it(self):
        self.cause(self.base)
        got = models_setup.probe_role("analyst")
        model_status.keep(self.factory, "analyst", got, person="Ilkka")
        kept = model_status.kept(self.factory)["analyst"]
        self.assertEqual(kept["diagnosis"]["cause"], "wrong_path")
        view = models_setup.models_view(probe=False)
        role = next(r for r in view["roles"] if r["role"] == "analyst")
        state = model_status.test_state(self.factory, role, kept)
        self.assertEqual(state["state"], "failed")
        self.assertIn("the base URL should be", state["said"])

    def test_FR_MDL1_AC_12_ask_rihma_proposes_the_fix_and_the_test_again_for_it_and_says_whose_it_is(self):
        self.point(self.factory, self.base, MODELS[0])
        model_status.keep(self.factory, "analyst", models_setup.probe_role("analyst"), person="Ilkka")
        a = ask(self.factory, "Fix the analyst's model endpoint", persona="it")
        self.assertEqual((a["by"], a["navigate"]["control"]), ("rule", "models_fix"))
        self.assertIn("the base URL should be", a["answer"])
        self.assertIn("every project on this machine", a["answer"])
        ops = {p["args"]["op"]: p for p in a["propose"]}
        self.assertEqual(set(ops), {"fix_model_endpoint", "test_model"})
        fix = ops["fix_model_endpoint"]
        self.assertEqual((fix["args"]["base_url"], fix["args"]["model"], fix["args"]["key_env"], fix["scope"]),
                         (self.base + "/v1", MODELS[0], KEY_ENV, "platform"))
        self.assertNotIn(FAKE_KEY, json.dumps(a))
        a = ask(self.factory, "my model is not working", persona="business_owner")
        self.assertEqual([p["args"]["op"] for p in a["propose"]], [])
        self.assertIn("IT's or a developer's", a["answer"])


class ModelFixRouteTest(CockpitTestCase, ProviderCase):
    def test_FR_MDL1_AC_12_the_proposed_fix_applied_through_the_cockpit_makes_the_test_pass(self):
        base = self.start_provider(self, self.tmp)
        self.point(self.factory, base, MODELS[0])
        status, out, _ = self.call("POST", "/api/connect/test", {"item": "model:*", "role": "analyst",
                                                                  "person": "Ilkka", "persona": "it"})
        self.assertEqual((status, out["ok"]), (200, False), out)
        fix = out["probe"]["diagnosis"]["proposal"]
        self.assertEqual(fix, {"base_url": base + "/v1"})
        status, out, _ = self.call("PUT", "/api/models/analyst", {"base_url": fix["base_url"], "model": MODELS[0],
                                                                   "key_env": KEY_ENV, "person": "Ilkka",
                                                                   "persona": "it"})
        self.assertEqual(status, 200, out)
        status, out, _ = self.call("POST", "/api/connect/test", {"item": "model:*", "role": "analyst",
                                                                  "person": "Ilkka", "persona": "it"})
        self.assertEqual((status, out["ok"]), (200, True), out)
        self.assertNotIn("diagnosis", model_status.kept(self.factory)["analyst"])


if __name__ == "__main__":
    unittest.main()
