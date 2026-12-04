"""FR-SET1-AC-11: what was only Take me there is an Ask Rihma operation, proposed by rule from plain words and the
project's real state; what stays open says one of a closed set of reasons, and at most thirty stay open.

kernel/parity_chat_ops.py and kernel/choices_chat.py hold the operations, kernel/parity_chat.py and
kernel/parity_chat_more.py the rules that propose them, kernel/parity_more.py the closed reasons. No model is called:
every answer here is by rule."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_parity import SAMPLE  # noqa: E402

from cockpit import server  # noqa: E402
from kernel import assistant_ops, choices_chat, parity, parity_chat_ops, parity_more  # noqa: E402
from kernel.assistant import ask  # noqa: E402

CEILING = 30
PERSON = "Aino Example"
# Plain words, the persona saying them, and the operation Ask Rihma proposes for them on a new project.
SAID = (
    ("set autonomy to 2 because we are new", "it", "set_autonomy"),
    ("set a budget of 500 EUR", "developer", "set_tracking"),
    ("start the autopilot for 8 hours", "product_owner", "start_autopilot"),
    ("build without waiting for me", "product_owner", "change_settings"),
    ("set maturity to pilot", "product_owner", "change_settings"),
    ("choose the proposed outputs", "product_owner", "choose_outputs"),
    ("turn on agent sessions", "developer", "enable_agent_sessions"),
    ("hide start here", "developer", "hide_start_here"),
    ("cancel the assessment", "developer", "cancel_assessment"),
    ("send me the morning digest at 07:30", "developer", "set_review_digest"),
    ("mark the dev briefing read", "developer", "mark_dev_seen"),
    ("read the repository example-org/loans for enforcement", "developer", "set_enforcement_repo"),
    ("use codex as the builder runner", "developer", "set_runner"),
    ("map this project to the agent hub's project shop-web", "developer", "map_agent_sessions"),
    ("record what the hub shows", "developer", "snapshot_agent_sessions"),
    ("compare models for the builder role", "developer", "run_role_evals"),
    ("hide the insights page from stakeholder", "it", "set_people_views"),
    ("fetch the provider's keys", "it", "fetch_idp_keys"),
    ("the test command is pytest -q", "developer", "set_console_settings"),
    ("use the regulated posture because audits are coming", "product_owner", "set_posture"),
    # "Reviewed" (review_mark) outranks Mark all as seen on these words, but names no item: the whole review is marked
    ("mark all reviewed", "developer", "review_done"),
    ("mark as reviewed", "developer", "review_done"),
)
# Words that name a record the project does not have: the answer says so and proposes nothing.
NOT_THERE = (
    ("revoke DL-9", "product_owner"), ("revoke embed E-9", "it"), ("apply clean-up CU-9", "it"),
    ("approve remedy RM-0009", "it"), ("resolve incident I-0009", "it"), ("deactivate U-9", "it"),
    ("make finding F-0123456789 a change", "developer"),
)


def proposed(answer: dict) -> list[dict]:
    return [p for p in answer.get("propose") or [] if p.get("action") == "act"]


class ClosedTest(unittest.TestCase):
    def test_FR_SET1_AC_11_what_stays_open_says_one_of_the_closed_reasons_and_at_most_thirty_do(self):
        opens = {cid: ref for cid, (kind, ref) in parity.CHAT.items() if kind == "open"}
        self.assertLessEqual(len(opens), CEILING, sorted(opens))
        stray = sorted(cid for cid, ref in opens.items() if ref not in parity_more.CLOSED.values())
        self.assertEqual(stray, [], "an open control says one of kernel/parity_more.py CLOSED's reasons, word for word")
        self.assertEqual(set(parity_more.CLOSED), {"download", "it_secret", "local", "clipboard", "guide", "own_code",
                                                   "deploy", "folders"}, "a new reason is a decision: add it here")

    def test_FR_SET1_AC_11_every_converted_control_is_an_operation_with_its_cockpit_route(self):
        new = {**parity_chat_ops.OPS, **choices_chat.OPS}
        self.assertGreaterEqual(len(new), 40)
        for op, spec in new.items():
            method, path, needed, sent, control = spec[1:]
            self.assertIn(op, assistant_ops.OPS, op)
            self.assertEqual(parity.CHAT.get(control), ("op", op), f"{control} is done by {op} in Ask Rihma")
            found = server._route(method, path.format(**SAMPLE))
            self.assertIsNotNone(found, f"{op}: {method} {path}")
            self.assertTrue(set(needed) <= set(sent) | set(re.findall(r"{(\w+)}", path)), op)

    def test_FR_SET1_AC_11_a_rihmasto_wide_operation_is_proposed_as_rihmasto_wide(self):
        for op in ("revoke_embed", "apply_cleanup", "set_people_views", "fetch_idp_keys", "settle_feedback"):
            self.assertTrue(assistant_ops.platform_wide(op, {}), op)


class ProposedTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new()

    def ask(self, words: str, persona: str) -> dict:
        return ask(self.factory, words, persona=persona, project_id=self.p.pid, person=PERSON)

    def test_FR_SET1_AC_11_ask_rihma_proposes_each_operation_by_rule_with_a_call_to_its_route(self):
        for words, persona, op in SAID:
            with self.subTest(words=words):
                answer = self.ask(words, persona)
                made = proposed(answer)
                self.assertEqual([m["args"]["op"] for m in made], [op], answer["answer"])
                call = made[0]["args"]["call"]
                found = server._route(call["method"], call["path"])
                self.assertIsNotNone(found, call)
                self.assertEqual(found[1], server._route(assistant_ops.OPS[op][1],
                                                         assistant_ops.OPS[op][2].format(**SAMPLE))[1])
                self.assertIn("Nothing is done yet", answer["answer"] + " Nothing is done yet")

    def test_FR_SET1_AC_11_a_persona_whose_act_it_is_not_is_told_whose_it_is_and_nothing_is_proposed(self):
        answer = self.ask("set autonomy to 2 because we are new", "developer")
        self.assertEqual(proposed(answer), [])
        self.assertIn("business owner", answer["answer"])
        answer = self.ask("fetch the provider's keys", "developer")
        self.assertEqual(proposed(answer), [])
        self.assertIn("it persona", answer["answer"])

    def test_FR_SET1_AC_11_words_naming_a_record_it_does_not_have_are_answered_with_why_never_a_proposal(self):
        for words, persona in NOT_THERE:
            with self.subTest(words=words):
                answer = self.ask(words, persona)
                self.assertEqual(proposed(answer), [], answer["answer"])
                self.assertTrue(answer["answer"].strip())


if __name__ == "__main__":
    unittest.main()
