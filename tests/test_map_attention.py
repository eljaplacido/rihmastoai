"""FB-0003: the Live map's "needs attention" (FR-LMP1-AC-4, kernel/map_attention.py, kernel/map_chat.py): what needs
you on the map is listed in words with where to fix it, the same in Ask Rihma, in a project and across them, and no
lens hides it (the cockpit's own rule in cockpit/static/mycelium.js, checked here).

Projects are invented in a temporary home; the local agents' sessions are a stand-in, nothing reads the person's home.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_live_map_attention import LiveMapCase  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import assistant, map_attention, map_chat  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.project_archive import archive  # noqa: E402

JS = Path(__file__).resolve().parent.parent / "cockpit" / "static" / "mycelium.js"


class MapAttentionTest(LiveMapCase):
    def test_FR_LMP1_AC_4_the_live_map_lists_what_needs_you_in_words_with_where_to_fix_it(self):
        Canon(self.p).card("question", "Which region first?")                       # an open decision: attention
        ch.post(self.p, author=ch.agent("helper", "Dana Example", "developer"), kind="progress", text="Two left.")
        items = {i["id"]: i for i in map_attention.needs_you(self.p)}
        self.assertEqual(items["hitl"]["state"], "attention")
        self.assertEqual(items["hitl"]["route"], f"#/p/{self.p.pid}/loop")
        self.assertEqual(items["spec"]["state"], "missing")                           # no compiled contract
        self.assertEqual(items["spec"]["route"], f"#/p/{self.p.pid}/spec")
        self.assertEqual(items["spec"]["layer_word"], "Rihmasto")
        self.assertEqual(items["ide_agents"]["layer_word"], "your IDE and tools")
        self.assertNotIn("channel", items)                                            # active: nothing to do
        self.assertEqual(next(iter(items)), "hitl")                                   # attention first
        said = assistant.ask(self.factory, "what needs attention on the map?", persona="developer",
                             project_id=self.p.pid)
        self.assertEqual(said["navigate"], {"route": f"#/p/{self.p.pid}/map", "control": "map_attention"})
        self.assertIn("People in the loop (Rihmasto) needs attention: 1 open decision.", said["answer"])
        self.assertIn("Spec & contract (Rihmasto) not connected yet (a blind spot, not a failure)", said["answer"])
        self.assertIn(f"Open: #/p/{self.p.pid}/loop", said["answer"])
        for q in ("what needs me on the live map?", "what does the map say needs me", "blind spots on the map"):
            got = assistant.ask(self.factory, q, persona="developer", project_id=self.p.pid)
            self.assertEqual([i["id"] for i in got["map_attention"]], list(items), q)

    def test_FR_LMP1_AC_4_across_projects_the_most_first_opening_the_worst_projects_map(self):
        Canon(self.p).card("question", "Which region first?")
        Canon(self.p).card("question", "Which colour?")
        other = self.new(title="Rooms")
        gone = self.new(title="Old rooms")
        archive(self.factory, gone.pid, person="Aino", persona="business_owner", reason="a copy")
        got = assistant.ask(self.factory, "what needs attention on the map?", persona="developer")
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/map", "control": "map_attention"})
        rows = {r["project"]: r for r in got["map_attention_across"]}
        self.assertEqual(list(rows)[0], self.p.pid)                                   # an open decision: worst
        self.assertIn(other.pid, rows)
        self.assertNotIn(gone.pid, rows)                                              # archived: left out
        self.assertIn(f"- Loans: {rows[self.p.pid]['count']} (first: People in the loop", got["answer"])
        self.assertEqual(got["propose"], [])
        self.assertIsNone(map_chat.answer(self.factory, "what is on the board?", None, "developer"))

    def test_FR_LMP1_AC_4_no_lens_hides_what_needs_you_in_the_views_own_rule(self):
        js = JS.read_text(encoding="utf-8")
        rule = re.search(r"const needsYou = \(n\) => (.+);", js)
        self.assertIsNotNone(rule)
        self.assertEqual(set(re.findall(r'n\.state === "(\w+)"', rule.group(1))), set(map_attention.NEEDS))
        body = js[js.index("function matchesFilter"):js.index("const LAYER_WORD")]
        self.assertLess(body.index('if (group === "attention") return needsYou(node);'), body.index("const lensOk"))
        listing = js[js.index("function attentionList"):js.index("function drawSvg")]
        self.assertEqual(listing.count('"data-control": "map_attention"'), 2)         # the list and its empty note
        words = dict(re.findall(r"(\w+): \"([^\"]+)\"", js[js.index("const LAYER_WORD"):].split("\n", 1)[0]))
        self.assertEqual(words, map_attention.LAYER_WORD)                             # the same words as Ask's


if __name__ == "__main__":
    import unittest

    unittest.main()
