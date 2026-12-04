"""FR-CTX1-AC-9 (M-213): give missing knowledge to an agent (kernel/context_knowledge.py, kernel/context_chat.py).

A term in the project's records but in no agent's context pack gets a proposal in Ask Rihma, drafted from the record
that holds it. Confirming it (the route the proposal names, signed) puts the term in the hand-off brief, so the
hand-off pack and the MCP hand-off tool carry it; retiring it takes it out again. A credential is refused, and a
persona that does not write knowledge for the agents is told whose act it is.
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402
from test_context import planned  # noqa: E402

from kernel import agent_bridge as bridge  # noqa: E402
from kernel import context_chat, context_knowledge, context_packs  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.context_surfaces import MCP_PERSON  # noqa: E402
from mcp.server import RihmaMCP  # noqa: E402

TERM = "pier crew"
MATERIAL = {"files": [], "note": "The pier crew signs out the drills at dawn. The night crew only borrows laptops."}
TOKEN = "gh" + "p_" + "a1B2c3D4e5" * 4      # credential-shaped, made here so no file holds one


def _held(case):
    p = planned(case)
    p.write("material.json", MATERIAL)       # held in the material map, which no agent's pack carries
    return p


class KnowledgeTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        lanes = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        lanes.start()
        self.addCleanup(lanes.stop)
        self.p = _held(self)

    def kinds(self):
        return [r["event"]["kind"] for r in self.p.ledger().records()]

    def test_FR_CTX1_AC_9_a_term_held_in_no_pack_is_proposed_drafted_from_its_record_with_its_surfaces(self):
        out = ask(self.factory, f"Why didn't Rihma know about the {TERM}?", persona="developer",
                  project_id=self.p.pid)
        self.assertIn("in no agent's context pack", out["answer"])
        self.assertIn("the hand-off brief and the MCP tools", out["answer"])
        [p] = out["propose"]
        self.assertEqual(p["args"]["op"], "add_context_knowledge")
        self.assertEqual(p["args"]["term"], TERM)
        self.assertEqual(p["args"]["text"], "The pier crew signs out the drills at dawn.")
        self.assertEqual(p["args"]["source"], "the material map")
        self.assertEqual(p["args"]["call"]["path"], f"/api/projects/{self.p.pid}/context/knowledge")
        nowhere = ask(self.factory, "Why didn't Rihma know about the harbour master?", persona="developer",
                      project_id=self.p.pid)
        self.assertIn("not in this project's records", nowhere["answer"])
        self.assertIn("tell the agents that harbour master means", nowhere["answer"])
        self.assertEqual(nowhere["propose"], [])
        ops = ask(self.factory, f"Why didn't Rihma know about the {TERM}?", persona="operations",
                  project_id=self.p.pid)
        self.assertEqual(ops["propose"], [])
        self.assertIn("switch persona", ops["answer"])

    def test_FR_CTX1_AC_9_confirming_puts_the_term_in_the_brief_the_handoff_pack_and_the_mcp_tool(self):
        self.assertNotIn(TERM, bridge.render(bridge.brief(self.p)))
        d = context_knowledge.draft(self.p, TERM)
        note = context_knowledge.add(self.p, term=d["term"], text=d["text"], source=d["source"], person="Aino",
                                     persona="product_owner", reason="the agents asked")
        self.assertEqual((note["id"], note["surfaces"]), ("K-1", ["handoff", "mcp"]))
        self.assertIn("context_knowledge_added", self.kinds())
        md = bridge.render(bridge.brief(self.p))
        self.assertIn("## What the team told agents", md)
        self.assertIn("**pier crew**: The pier crew signs out the drills at dawn. (K-1, from the material map)", md)
        handoff = context_packs.build(self.factory, self.p, "handoff")
        self.assertIn(TERM, handoff["text"])
        self.assertIn("Hand-off brief", context_chat.known_where(self.factory, self.p, TERM)["in_packs"])
        server = RihmaMCP(self.factory, person=MCP_PERSON, persona="developer")
        res = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "rihma_handoff", "arguments": {"pid": self.p.pid}}})["result"]
        self.assertIn(TERM, res["structuredContent"]["markdown"])
        self.assertEqual(res["structuredContent"]["brief"]["knowledge"], [{"id": "K-1", "term": TERM}])
        context_knowledge.retire(self.p, "K-1", person="Aino", persona="product_owner", reason="settled")
        self.assertNotIn(TERM, bridge.render(bridge.brief(self.p)))
        self.assertIn("context_knowledge_retired", self.kinds())
        self.assertTrue(context_knowledge.view(self.p)["notes"][0]["retired"])
        with self.assertRaises(ValueError):
            context_knowledge.retire(self.p, "K-1", person="Aino", persona="product_owner")

    def test_FR_CTX1_AC_9_an_mcp_only_note_is_in_the_tool_in_full_and_not_in_the_brief(self):
        context_knowledge.add(self.p, term="dawn", text="Dawn is 05:30 at the pier.", surfaces=["mcp"],
                              person="Aino", persona="developer")
        b = bridge.brief(self.p)
        self.assertNotIn("Dawn is 05:30", bridge.render(b))
        self.assertEqual(bridge.header(b)["knowledge"], [{"id": "K-1", "term": "dawn", "text": "Dawn is 05:30 at "
                                                         "the pier.", "source": "a person"}])

    def test_FR_CTX1_AC_9_an_assistant_surface_note_reaches_ask_rihma_and_retires_cleanly(self):
        from kernel import assistant

        term = "harbour watch"
        body = "The harbour watch hands over the radios at 18:00."
        self.assertNotIn("Ask Rihma", context_chat.known_where(self.factory, self.p, term)["in_packs"])
        note = context_knowledge.add(self.p, term=term, text=body, surfaces=["assistant"], person="Aino",
                                     persona="developer")
        self.assertEqual(note["surfaces"], ["assistant"])
        snap = assistant.snapshot(self.factory, project=self.p, persona="developer")
        self.assertTrue(any(n["id"] == note["id"] and n["term"] == term for n in snap["project"].get("knowledge", [])))
        pack = context_packs.build(self.factory, self.p, "assistant", persona="developer")
        self.assertIn(body, pack["text"])
        self.assertIn("Ask Rihma", context_chat.known_where(self.factory, self.p, term)["in_packs"])
        why = ask(self.factory, f"Why didn't Rihma know about the {term}?", persona="developer",
                  project_id=self.p.pid)
        self.assertIn("Ask Rihma", why["answer"])
        self.assertEqual(why["propose"], [])
        context_knowledge.retire(self.p, note["id"], person="Aino", persona="developer", reason="old")
        snap_after = assistant.snapshot(self.factory, project=self.p, persona="developer")
        self.assertNotIn("knowledge", snap_after["project"])
        self.assertNotIn("Ask Rihma", context_chat.known_where(self.factory, self.p, term)["in_packs"])

    def test_FR_CTX1_AC_9_a_credential_is_refused_and_only_a_person_in_a_writing_persona_gives(self):
        with self.assertRaises(ValueError):
            context_knowledge.add(self.p, term="deploy key", text=f"The deploy key is {TOKEN}", person="Aino",
                                  persona="developer")
        self.p.write("material.json", {"note": f"The vault token is {TOKEN} for the crew."})
        self.assertTrue(context_knowledge.draft(self.p, "vault token")["refused"])
        with self.assertRaises(context_knowledge.KnowledgeRefused):
            context_knowledge.add(self.p, term="x", text="y", person="Aino", persona="operations")
        with self.assertRaises(context_knowledge.KnowledgeRefused):
            context_knowledge.add(self.p, term="x", text="y", person="agent", persona="developer")
        with self.assertRaises(ValueError):
            context_knowledge.add(self.p, term="x", text="y" * 1001, person="Aino", persona="developer")
        self.assertNotIn(TOKEN, json.dumps(self.p.read(context_knowledge.FILE, None) or {}))
        said = ask(self.factory, f"Tell the agents that the deploy key is {TOKEN}", persona="developer",
                   project_id=self.p.pid)
        self.assertIn("never given to an agent", said["answer"])
        self.assertEqual(said["propose"], [])

    def test_FR_CTX1_AC_9_ask_rihma_tells_lists_and_retires_by_rule(self):
        told = ask(self.factory, "Tell the agents that the night shift means the 22-06 crew at the pier.",
                   persona="developer", project_id=self.p.pid)
        [p] = told["propose"]
        self.assertEqual((p["args"]["op"], p["args"]["term"]), ("add_context_knowledge", "the night shift"))
        self.assertEqual(p["args"]["text"], "the 22-06 crew at the pier")
        context_knowledge.add(self.p, term="night shift", text="the 22-06 crew", person="Aino", persona="developer")
        listed = ask(self.factory, "What did we tell the agents?", persona="developer", project_id=self.p.pid)
        self.assertIn("K-1 “night shift” to the hand-off brief and the MCP tools", listed["answer"])
        gone = ask(self.factory, "Stop telling the agents about night shift", persona="developer",
                   project_id=self.p.pid)
        [r] = gone["propose"]
        self.assertEqual((r["args"]["op"], r["args"]["note"]), ("retire_context_knowledge", "K-1"))
        self.assertEqual(r["args"]["call"]["path"], f"/api/projects/{self.p.pid}/context/knowledge/K-1/retire")


class KnowledgeRoutesTest(CockpitTestCase):
    def test_FR_CTX1_AC_9_the_cockpit_drafts_gives_lists_and_retires_signed(self):
        with mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")}):
            p = _held(self)
            base = f"/api/projects/{p.pid}/context/knowledge"
            status, d, _ = self.call("GET", base + "/draft?term=pier%20crew")
            self.assertEqual(status, 200, d)
            self.assertEqual((d["source"], d["in_packs"]), ("the material map", []))
            status, out, _ = self.call("POST", base, {"term": d["term"], "text": d["text"], "source": d["source"],
                                                      "person": "Aino", "persona": "operations"})
            self.assertEqual(status, 403, out)
            status, out, _ = self.call("POST", base, {"term": d["term"], "text": d["text"], "source": d["source"],
                                                      "surfaces": ["handoff"], "person": "Aino",
                                                      "persona": "developer"})
            self.assertEqual(status, 201, out)
            self.assertIn("pier crew", out["preview"])
            status, again, _ = self.call("GET", base + "/draft?term=pier%20crew")
            self.assertEqual(again["in_packs"], ["Hand-off brief"])
            status, view, _ = self.call("GET", base)
            self.assertEqual((view["active"], view["scope"]), (1, "this project only"))
            status, out, _ = self.call("POST", base + "/K-1/retire", {"person": "Aino", "persona": "developer"})
            self.assertEqual(status, 200, out)
            status, out, _ = self.call("POST", base + "/K-9/retire", {"person": "Aino", "persona": "developer"})
            self.assertEqual(status, 404, out)


if __name__ == "__main__":
    unittest.main()
