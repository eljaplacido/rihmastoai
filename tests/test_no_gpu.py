"""FR-SET1-AC-14: Rihmasto needs no GPU. Every role in the shipped routing has a hosted path, and Ask Rihma says so
from the routing the factory runs on, by rule, with the next step by state; the docs never present a GPU box as the
place the kernel or the cockpit runs. Every endpoint and machine here is made up; nothing is reached.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import isolated_routing  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant, gpu_chat, machines, model_status  # noqa: E402
from kernel.confidential import is_local  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
QUESTIONS = ("Do I need a GPU?", "can I run without a GPU", "is a GPU required?", "do I need a graphics card",
             "tarvitsenko gpu:n", "Tarvitsenko näytönohjaimen?")
LEAD = "No. Every role routes to a hosted model or your coding agent; a local GPU only adds local models as an option."
BOX = "gpu" + "-box"          # built from pieces so this file never matches itself


class NoGpuCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.folder = isolated_routing(self, self.tmp)
        self.factory = Factory(self.tmp / "home", clock=FixedClock())

    def overlay(self, data: dict) -> None:
        (self.folder / "routing.local.json").write_text(json.dumps(data), encoding="utf-8")


class RoutingTest(NoGpuCase):
    def test_FR_SET1_AC_14_every_role_in_the_shipped_routing_has_a_hosted_path(self):
        routing = json.loads((REPO / "kernel" / "routing.json").read_text(encoding="utf-8"))
        for role, spec in routing["roles"].items():
            eps = [spec.get("endpoint"), (spec.get("fallback") or {}).get("endpoint")]
            hosted = [e for e in eps if e and not is_local(routing["endpoints"][e]["url"], routing["endpoints"][e])]
            self.assertTrue(hosted, f"{role} has no hosted path")
        self.assertTrue(all(r["hosted"] for r in gpu_chat.paths(routing)))

    def test_FR_SET1_AC_14_ask_rihma_answers_every_wording_from_the_routing_and_never_as_a_machine(self):
        machines.add(self.factory, {"name": "gpu-server", "host": "203.0.113.7"}, person="Ilkka Example",
                     persona="it")
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": "set-for-the-test"}):
            for q in QUESTIONS:
                out = assistant.ask(self.factory, q, persona="developer")
                self.assertTrue(out["answer"].startswith(LEAD), (q, out["answer"]))
                self.assertIn("Nothing to do.", out["answer"])
                self.assertEqual((out["by"], out["navigate"]["route"]), ("rule", "#/models"))
        self.assertIsNone(gpu_chat.answer(self.factory, "Which machines are there?", None, "it"))
        self.assertFalse(gpu_chat.asks("connect the build machine"))

    def test_FR_SET1_AC_14_a_local_only_role_gets_the_preset_proposal_and_a_missing_key_opens_models_setup(self):
        self.overlay({"roles": {"assistant": {"model": "qwen3.6-35b", "endpoint": "local"}}})
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": "set-for-the-test"}):
            out = gpu_chat.answer(self.factory, "Do I need a GPU?", None, "developer")
        self.assertIn("assistant route only to a local model server", out["answer"])
        self.assertEqual([(p["action"], p["args"]["route"], p["args"]["control"]) for p in out["propose"]],
                         [("open", "#/models", "models_preset_all"), ("open", "#/models", "models_use_claude")])
        self.assertEqual(out["navigate"]["control"], "models_preset_all")
        (self.folder / "routing.local.json").unlink()
        os.environ.pop("OPENCODE_API_KEY", None)
        out = gpu_chat.answer(self.factory, "Do I need a GPU?", None, "developer")
        self.assertTrue(out["answer"].startswith(LEAD))
        self.assertIn("OPENCODE_API_KEY", out["answer"])                    # the name only
        self.assertEqual(out["navigate"]["control"], "models")
        self.assertEqual([(p["action"], p["args"]["route"], p["args"]["control"]) for p in out["propose"]],
                         [("open", "#/models", "models")])
        model_status.keep(self.factory, "builder", {"ok": True, "model": "m"}, person="Dana Example")
        roles = {r["role"]: r for r in gpu_chat.state(self.factory)["roles"]}
        self.assertEqual((roles["builder"]["last_test"], roles["verifier"]["last_test"]), (True, None))


class CockpitTest(CockpitTestCase):
    def test_FR_SET1_AC_14_the_cockpit_answers_the_gpu_question_by_rule_with_no_model(self):
        isolated_routing(self, self.tmp)
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": "set-for-the-test"}):
            status, out, _ = self.call("POST", "/api/assistant", {"question": "Do I need a GPU?",
                                                                  "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertTrue(out["answer"].startswith(LEAD), out["answer"])
        self.assertNotIn("machine", out["answer"].lower())


class DocsTest(unittest.TestCase):
    def test_FR_SET1_AC_14_no_shipped_doc_presents_a_gpu_box_as_where_the_kernel_runs(self):
        allowed = {"docs/guides/local-models.md", "docs/guides/gateway.md"}
        place = re.compile(r"(?:runs the kernel|run the kernel|the cockpit)[^.\n]{0,40}\bGPU (?:box|machine)\b"
                           r"|ssh [^\n]*" + BOX + r"|" + BOX + r"\.local", re.IGNORECASE)
        named = ("README.md", "docs/cockpit.md", "docs/getting-started.md", "docs/acceptance.md", "cockpit/server.py",
                 "kernel/adopt_origin.py")
        found = []
        for top in ("README.md", "docs", "kernel", "cockpit"):
            paths = [REPO / top] if top.endswith(".md") else (REPO / top).rglob("*")
            for path in paths:
                rel = path.relative_to(REPO).as_posix()
                if path.suffix not in (".md", ".py") or rel in allowed or not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8", errors="replace").replace("test-paved-road-" + BOX, "")
                if place.search(text) or (rel in named and re.search(r"gpu[- ]box", text, re.IGNORECASE)):
                    found.append(rel)
        self.assertEqual(found, [])
        self.assertIn("No GPU needed", (REPO / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
