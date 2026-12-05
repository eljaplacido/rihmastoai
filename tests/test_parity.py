"""FR-SET1-AC-8: UI and chat parity. Every control of the cockpit's map that changes something can be done through
Ask Rihma (an action, an operation, a walkthrough, a goal step, a chat answer) or has a recorded reason; every
assistant action and operation has its control; every signed command has its cockpit route or a recorded reason.
kernel/parity.py holds the tables; this test reads them against the code, so whatever is added without its other
half fails here until it gets one."""

import importlib
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_cli_capability import leaves  # noqa: E402

from cockpit import server  # noqa: E402
from kernel import assistant_ops, copilot, parity  # noqa: E402
from kernel.assistant_rules import ACTIONS, ui_map  # noqa: E402
from kernel.cli import build_parser  # noqa: E402

KINDS = ("action", "op", "walk", "goal", "chat", "open")
SAMPLE = {"pid": "loans-0a1b2c", "item": "checks", "suggestion": "nightly_gate", "automation_id": "AU-001",
          "check": "secrets", "proposal": "OPT-0123456789",   # an Agent operations proposal (FR-AOP1)
          "source": "SRC-1",   # a project's own source (FR-SRC1)
          "epic": "E-1",   # an epic (FR-S2)
          "group": "cause.ci_failing",   # the open incidents of one cause (FR-HEAL1-AC-14)
          "code": "CHECKOUT",   # a project's own epic, by its own code (FR-S2-AC-4)
          # what was only Take me there (FR-SET1-AC-11): the ids its routes take; "builder" is also a role of
          # Models setup (FR-MDL1)
          "stage": "3", "delegation": "DL-1", "embed": "E-1", "role": "builder", "message": "M-1",
          "eval_finding": "F-0123456789", "cleanup": "CU-1", "feedback_proposal": "FP-0001", "remedy": "RM-0001",
          "incident": "I-0001", "fix": "F-0001", "user": "U-1",
          "feedback": "FB-0001"}   # an item of Rihmasto's own feedback loop (FR-FBL1)
# Each build area adds the path values its operations name in its own block: SAMPLE.update({...}).
# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
SAMPLE.update({"name": "web-prod"})   # a followed deployment
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
SAMPLE.update({"feed": "IF-1"})
# <<< ins

# >>> square-signals-tools: webhook sources in the cockpit (FR-SIG1-AC-16)
SAMPLE.update({"hook": "tracker"})
# <<< square-signals-tools

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
# <<< rev

# >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
# <<< conn

# >>> agent-connect-hooks: pause, resume, re-run, set up, connect any agent; held decisions (FR-SWM2, FR-QRM1)
SAMPLE.update({"card": "C-001"})   # a card endorsed from a viewpoint (endorse_card)
# <<< agent-connect-hooks
# >>> w5-agent-delivery-asks: work and asks delivered to agents where they are (FR-XAG2)
SAMPLE.update({"id": "XQ-0a1b2c"})   # an inbox token revoked (kernel/ask_inbox_chat.py revoke_ask_inbox)
# <<< w5-agent-delivery-asks
# >>> context-knowledge-graph: knowledge given to agents (FR-CTX1-AC-9)
SAMPLE.update({"note": "K-1"})
# <<< context-knowledge-graph
# >>> w5-gft: governance, feedback and teams (FR-ITR1)
SAMPLE.update({"reply": "M-0001"})   # a Telegram reply proposed as an ask's answer
# <<< w5-gft
# >>> insights-capacity: endorse a decision from a viewpoint (FR-JDG1)
SAMPLE.update({"card": "C-0001"})
# <<< insights-capacity
# >>> w5-aia: the first notification channel (FR-NOT1)
SAMPLE.update({"subscription": "SUB-001"})   # a relay subscription, tested
# <<< w5-aia
# >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1..3, FR-CAU1, FR-CAU2, FR-SCH1)
SAMPLE.update({"version": "2"})   # a model version (kernel/model_versions.py)
# <<< smc


def walkthroughs() -> set:
    from kernel.walkthrough_adopt import FLOWS as ADOPT
    from kernel.walkthrough_areas_more import FLOWS as AREAS  # the area tours (FR-WLK2)
    from kernel.walkthrough_more import FLOWS as MORE

    return set(ADOPT) | set(MORE) | set(AREAS)


def signed_commands() -> set:
    return {name for name, p in leaves(build_parser()).items()
            if any(a.dest in ("person", "requested_by") and a.option_strings for a in p._actions)}


class ParityTest(unittest.TestCase):
    def test_FR_SET1_AC_8_every_control_that_changes_something_has_a_chat_path_or_a_recorded_reason(self):
        controls = {c["id"] for c in ui_map()["controls"]}
        both = parity.READS & set(parity.CHAT)
        self.assertEqual(both, set(), "a control is either a read or has a chat path, never both")
        missing = sorted(controls - parity.READS - set(parity.CHAT))
        self.assertEqual(missing, [], "add these controls to kernel/parity.py: READS if they change nothing, "
                                      "else CHAT with how Ask Rihma does the same (or a recorded reason)")
        stale = sorted((parity.READS | set(parity.CHAT)) - controls)
        self.assertEqual(stale, [], "these are in kernel/parity.py but not on the map (cockpit/ui_map.json)")
        walks, intents = walkthroughs(), set(copilot.INTENTS)
        for cid, (kind, ref) in parity.CHAT.items():
            self.assertIn(kind, KINDS, cid)
            if kind == "action":
                self.assertIn(ref, ACTIONS, cid)
            elif kind == "op":
                self.assertIn(ref, assistant_ops.OPS, cid)
            elif kind == "walk":
                self.assertIn(ref, walks, cid)
            elif kind == "goal":
                self.assertIn(ref, intents, cid)
            elif kind == "chat":
                module, _, name = ref.partition(":")
                self.assertTrue(callable(getattr(importlib.import_module(module), name, None)), (cid, ref))
            else:
                self.assertGreater(len(ref), 20, f"{cid}: a recorded reason, in words")

    def test_FR_SET1_AC_8_every_assistant_action_and_operation_has_its_control_and_its_cockpit_route(self):
        controls = {c["id"] for c in ui_map()["controls"]}
        self.assertEqual(set(parity.ACTION_CONTROLS), set(ACTIONS), "every assistant action has its control")
        for action, control in parity.ACTION_CONTROLS.items():
            self.assertIn(control, controls, action)
        routes = {name for _, _, name in server.ROUTES}
        for op, (label, method, path, needed, sent, control) in assistant_ops.OPS.items():
            self.assertIn(control, controls, op)
            self.assertTrue(label, op)
            self.assertIsInstance(sent, tuple, op)
            filled = path.format(**SAMPLE)
            found = server._route(method, filled)
            self.assertIsNotNone(found, f"{op}: {method} {filled} is not a cockpit route")
            self.assertIn(found[1], routes, op)
            for key in re.findall(r"\{(\w+)\}", path):
                self.assertIn(key, ("pid", *needed), op)
        # every operation is a chat path of some control, so nothing in Ask Rihma lacks its click
        self.assertEqual(set(assistant_ops.OPS) - {ref for kind, ref in parity.CHAT.values() if kind == "op"}, set())

    def test_FR_SET1_AC_8_every_signed_command_has_its_cockpit_route_or_a_recorded_reason(self):
        signed = signed_commands()
        both = set(parity.CLI_ROUTES) & set(parity.CLI_WHY_NOT)
        self.assertEqual(both, set(), "a command has a route or a reason, never both")
        self.assertEqual(sorted(signed - set(parity.CLI_ROUTES) - set(parity.CLI_WHY_NOT)), [],
                         "add these signed commands to kernel/parity.py CLI_ROUTES (or CLI_WHY_NOT with a reason)")
        self.assertEqual(sorted((set(parity.CLI_ROUTES) | set(parity.CLI_WHY_NOT)) - signed), [],
                         "these are in kernel/parity.py but are not signed commands")
        writes = {name for method, _, name in server.ROUTES if method in ("POST", "PUT")}
        for command, route in parity.CLI_ROUTES.items():
            self.assertIn(route, writes, command)
        for command, why in parity.CLI_WHY_NOT.items():
            self.assertGreater(len(why), 20, command)

    def test_FR_SET1_AC_8_the_parity_check_fails_on_a_gap(self):
        """The tables are read, not trusted: a control, an operation or a command without its half is found."""
        controls = {c["id"] for c in ui_map()["controls"]} | {"a_new_button"}
        self.assertEqual(sorted(controls - parity.READS - set(parity.CHAT)), ["a_new_button"])
        signed = signed_commands() | {"frobnicate"}
        self.assertEqual(sorted(signed - set(parity.CLI_ROUTES) - set(parity.CLI_WHY_NOT)), ["frobnicate"])
        self.assertIsNone(server._route("POST", "/api/projects/x/frobnicate"))


if __name__ == "__main__":
    unittest.main()
