"""Who owns what, which decisions are logged and which contracts a project keeps (FR-STA1-AC-20).

Generic fixtures: OWNERS and MAINTAINERS files, a CODEOWNERS generated from a contracts registry that names its
reviewers, ADR files without decision ids (a template among them), schemas, fixtures, snapshots, a known-gaps list,
an OpenAPI file and a contract verify script that the coding agent's Stop hook runs. Ask Rihma names the owners of a
path (never a raw record), lists the decisions and contracts with next steps, and leaves "who decided" and "what
does the spec say" to their own answers. Every name here is invented.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import board_fakes as bf  # noqa: E402
import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import ask_state, project_scan, structure_signals_chat, work_ownership  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
CODEOWNERS = ("# Generated from contracts/registry.toml by tools/owners.py: do not edit\n"
              "*            @mira\n/src/api/    @api-team @olli\n/docs/       @writers\n")
REGISTRY = ('[contracts.orders]\nschema = "schemas/order.schema.json"\nreviewers = ["@api-team", "@olli"]\n\n'
            '[contracts.users]\nowners = ["@mira"]\n')
SETTINGS = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python tools/verify_contracts.py"}]}]}}
FILES = {
    ".github/CODEOWNERS": CODEOWNERS, "contracts/registry.toml": REGISTRY,
    "OWNERS": "- Mira Example\n- Olli Example\n", "MAINTAINERS.md": "# Maintainers\n\n- @mira (lead)\n",
    "docs/adr/0001-use-one-time-codes.md": "# Use one-time codes for sign-in\n\nStatus: accepted\n",
    "docs/adr/0002-keep-reports-monthly.md": "# Keep reports monthly\n",
    "docs/adr/0000-template.md": "# Title\n",
    "schemas/order.schema.json": "{}\n", "contracts/fixtures/order-ok.json": "{}\n",
    "tests/__snapshots__/order.snap": "x\n", "docs/known-gaps.md": "# Known gaps\n",
    "api/openapi.yaml": "openapi: 3.0.0\n", "tools/verify_contracts.py": "print('ok')\n",
    ".claude/settings.json": json.dumps(SETTINGS),
}


class ReadersTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.root = Path(tempfile.mkdtemp(dir=self.tmp))
        sf.write(self.root, FILES)
        self.files = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file())

    def test_FR_STA1_AC_20_owners_read_from_codeowners_rules_owner_lists_and_registry_reviewers(self):
        out = work_ownership.owners(self.root, self.files)
        co = out["codeowners"]
        self.assertTrue(co["generated"])
        self.assertEqual(co["generated_from"], "contracts/registry.toml")
        self.assertEqual([r["pattern"] for r in co["patterns"]], ["*", "/src/api/", "/docs/"])
        self.assertEqual(co["patterns"][1]["owners"], ["@api-team", "@olli"])
        self.assertEqual(co["rules"], 3)                                   # the count the status card shows
        lists = {f["path"]: f["owners"] for f in out["owner_files"]}
        self.assertEqual(lists["OWNERS"], ["Mira Example", "Olli Example"])
        self.assertIn("@mira", lists["MAINTAINERS.md"])
        self.assertEqual(out["registry"][0]["owners"], ["@api-team", "@mira", "@olli"])

    def test_FR_STA1_AC_20_yaml_registry_block_list_stops_at_next_key(self):
        yaml_root = Path(tempfile.mkdtemp(dir=self.tmp))
        sf.write(yaml_root, {"contracts/registry.yaml": (
            "contracts:\n"
            "  - name: orders\n"
            "    reviewers:\n"
            "      - @alice\n"
            "    files:\n"
            "      - schemas/order.json\n"
            "      - schemas/user.json\n"
            "  - name: users\n"
            "    owners:\n"
            "      # lead owner\n"
            "      - @bob\n"
            "    paths:\n"
            "      - src/users/\n"
        )})
        out = work_ownership.owners(yaml_root, ["contracts/registry.yaml"])
        self.assertEqual(out["registry"][0]["owners"], ["@alice", "@bob"])

    def test_FR_STA1_AC_20_adr_files_count_without_ids_and_the_template_is_left_out(self):
        out = work_ownership.decisions(self.root, self.files)
        self.assertEqual(out["ids"], 0)
        self.assertEqual(out["adr_files"], 2)
        self.assertEqual([a["title"] for a in out["adrs"]], ["Keep reports monthly", "Use one-time codes for sign-in"])
        self.assertEqual(out["first"]["path"], "docs/adr/0001-use-one-time-codes.md")

    def test_FR_STA1_AC_20_contracts_are_recognised_by_kind_with_the_verify_gate_and_its_stop_hook(self):
        rows = work_ownership.contracts(self.root, self.files)
        kinds = {r["kind"] for r in rows}
        self.assertTrue({"registry", "schema", "fixture", "snapshot", "known-gaps", "openapi", "verify"} <= kinds)
        gate = next(r for r in rows if r["kind"] == "verify")
        self.assertEqual((gate["path"], gate["stop_hook"]), ("tools/verify_contracts.py", True))


class ChatTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        bf.stand_in(self)

    def ask(self, q):
        return ask_state.answer(self.factory, q, self.p, "developer")

    def test_FR_STA1_AC_20_never_scanned_proposes_the_scan(self):
        out = self.ask("who owns src/api?")
        self.assertIn("never scanned", out["answer"])
        self.assertEqual(out["propose"][0]["args"]["op"], "scan_project")

    def test_FR_STA1_AC_20_the_owners_answer_names_the_owners_of_a_path_and_never_prints_a_record(self):
        sf.write(self.main, FILES)
        project_scan.scan(self.p, home=self.home, **DANA)
        out = self.ask("who owns src/api?")
        self.assertIn("@api-team, @olli", out["answer"])
        self.assertIn(".github/CODEOWNERS:3", out["answer"])
        self.assertIn("generated from contracts/registry.toml", out["answer"])
        self.assertNotIn("{", out["answer"])
        self.assertEqual(out["navigate"]["control"], "ps_owners")
        every = self.ask("who are the owners?")
        self.assertNotIn("{", every["answer"])
        self.assertIn("OWNERS names Mira Example", every["answer"])
        self.assertIn("its items name owners: Mira, Olli", every["answer"])

    def test_FR_STA1_AC_20_decisions_and_contracts_answers_with_next_steps(self):
        sf.write(self.main, FILES)
        project_scan.scan(self.p, home=self.home, **DANA)
        dec = self.ask("which decisions are logged?")
        self.assertIn("2 decision id(s), 2 ADR file(s)", dec["answer"])
        self.assertIn("ADR 0002: Keep reports monthly", dec["answer"])
        self.assertIn("Next:", dec["answer"])
        self.assertEqual(self.ask("any ADRs?")["navigate"]["control"], "ps_decisions")
        con = self.ask("which contracts does it keep?")
        self.assertIn("openapi:", con["answer"])
        self.assertIn("run by the coding agent's Stop hook", con["answer"])
        gate = self.ask("is there a contract verify gate?")
        self.assertEqual(gate["navigate"]["control"], "ps_contracts")

    def test_FR_STA1_AC_20_routing_leaves_who_decided_and_the_spec_to_their_own_answers(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        self.assertIsNone(structure_signals_chat.DECISIONS.search("who decided the login flow?"))
        self.assertIsNone(structure_signals_chat.DECISIONS.search("which decisions are waiting on me?"))
        self.assertIsNone(structure_signals_chat.CONTRACTS.search("what does the spec say?"))
        self.assertIsNone(structure_signals_chat.CONTRACTS.search("show me the evidence"))
        spec = self.ask("what does the spec say?")
        self.assertNotEqual((spec or {}).get("navigate", {}).get("control"), "ps_contracts")
        decided = self.ask("who decided the login flow?")
        self.assertNotEqual((decided or {}).get("navigate", {}).get("control"), "ps_decisions")
