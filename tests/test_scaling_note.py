"""Beyond one machine: the guide says honestly what is per machine and what already spans machines, the README and
the docs index link it, and Ask Rihma answers "can Rihmasto run on several machines / for a team / scale?" from the
home's real state (access mode, IT's proxy, the machines registered) with the next step and the guide."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from cockpit import server as cockpit_server  # noqa: E402
from kernel import machines, scaling_chat  # noqa: E402
from kernel import team as kteam  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
GUIDE = REPO / "docs" / "guides" / "scaling.md"
PERSON = "Aino Example"
PATH = re.compile(r"`((?:kernel|cockpit|tools|tests|mcp)/[\w./-]+\.(?:py|json))`")
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
# Questions with a scaling word that are another rule's: the control each one keeps.
KEEP_CONTROL = (("make the font scale bigger", "theme"), ("set the font scale to 1.2", "theme"),
                ("which other machines can run cells?", "machines_page"),
                ("how do I scale my product deployment?", "paved_roads"),
                ("build a booking tool we can use for our team", "teams_page"))
NOT_SCALING = ("we need a scalable API for orders", "make the product scale to 10k users",
               "is the plan ready for the team?")


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class GuideTest(unittest.TestCase):
    def test_the_readme_and_the_docs_index_link_the_guide(self):
        self.assertIn("](docs/guides/scaling.md)", text(REPO / "README.md"))
        self.assertIn("](guides/scaling.md)", text(REPO / "docs" / "README.md"))

    def test_the_guide_states_the_loopback_bind_the_cockpit_holds(self):
        guide = text(GUIDE)
        self.assertEqual(scaling_chat.LOOPBACK, cockpit_server.LOOPBACK)
        self.assertIn(f"bound to `{cockpit_server.LOOPBACK}` only", guide)
        for honest in ("No shared database", "No high availability", "No multi-writer", "Backup is yours",
                       "Two hosts must never write one home"):
            self.assertIn(honest, guide)

    def test_every_path_and_link_the_guide_names_exists(self):
        guide = text(GUIDE)
        named = PATH.findall(guide)
        self.assertGreater(len(named), 5)
        for path in named:
            self.assertTrue((REPO / path).exists(), path)
        for link in LINK.findall(guide):
            if not link.startswith("http"):
                self.assertTrue((GUIDE.parent / link).resolve().exists(), link)

    def test_sizing_gives_numbers_only_where_measured_and_says_not_measured_elsewhere(self):
        rows = [r for r in text(GUIDE).split("## Sizing", 1)[1].split("\n## ", 1)[0].splitlines()
                if r.startswith("| ") and not r.startswith("| Question")]
        self.assertGreater(len(rows), 3)
        for row in rows:
            cells = [c.strip() for c in row.strip("|").split("|")]
            self.assertTrue(cells[1] == "not measured" or cells[2], row)   # a number names where it comes from
        self.assertGreaterEqual(sum("not measured" in r for r in rows), 2)

    def test_about_help_in_the_map_takes_the_scaling_words(self):
        control = next(c for c in ui_map()["controls"] if c["id"] == "about_help")
        for word in ("scale", "several machines"):
            self.assertIn(word, control["synonyms"])


class ScalingChatTest(FactoryTestCase):
    def asked(self, q: str) -> dict:
        return ask(self.factory, q, persona="developer")

    def test_each_scaling_question_gets_the_rule_answer_with_the_guide(self):
        for q in ("Can Rihmasto run on several machines?", "can it scale?", "does Rihmasto scale for a team?",
                  "can we run Rihmasto for a whole team?", "is there high availability?",
                  "can I use it across multiple servers?"):
            out = self.asked(q)
            self.assertIn(scaling_chat.GUIDE, out["answer"], q)
            self.assertIn("Access here:", out["answer"], q)
            self.assertEqual(out["navigate"]["route"], "#/settings", q)

    def test_other_questions_are_not_taken(self):
        for q in ("add a machine", "test the machine", "what is the assessment score?", "how do I get started?",
                  "which machines do I have?", *NOT_SCALING, *(q for q, _ in KEEP_CONTROL)):
            self.assertFalse(scaling_chat.asks(q), q)

    def test_questions_another_rule_owns_keep_their_answer(self):
        for q, control in KEEP_CONTROL:   # the font size, machines, a product's deploy, teams: theirs, not scaling
            out = self.asked(q)
            self.assertNotIn("Access here:", out["answer"], q)
            self.assertEqual((out.get("navigate") or {}).get("control"), control, q)
        for q in NOT_SCALING:   # a product's need or a plan's readiness is never the scaling answer
            self.assertNotIn("Access here:", self.asked(q)["answer"], q)

    def test_solo_with_no_machines_says_so_and_points_to_team_mode(self):
        out = scaling_chat.answer(self.factory, "can rihmasto scale?", None, "developer")
        self.assertIn("solo: one person holds every persona", out["answer"])
        self.assertIn("IT's sign-in proxy: none set", out["answer"])
        self.assertIn("Machines registered: none yet", out["answer"])
        self.assertIn("Settings > People and access", out["answer"])
        self.assertEqual(out["navigate"]["control"], "people_mode")
        self.assertEqual(out["propose"], [])                     # a read: nothing proposed, nothing written

    def test_team_mode_and_registered_machines_are_read_from_the_home(self):
        kteam.name_solo(self.factory, PERSON)
        kteam.set_mode(self.factory, "team", person=PERSON, persona="it")
        machines.add(self.factory, {"name": "build-server", "reach": "ssh", "address": "build-server"},
                     person=PERSON, persona="it")
        out = scaling_chat.answer(self.factory, "can Rihmasto run on several machines?", None, "it")
        self.assertIn("team mode: each person signs as themselves", out["answer"])
        self.assertIn("Machines registered: 1 (build-server)", out["answer"])
        self.assertIn("Test connection", out["answer"])
        self.assertEqual(out["navigate"]["control"], "machines_page")
        self.assertEqual(scaling_chat.facts(self.factory)["mode"], kteam.mode(self.factory))

    def test_reading_writes_nothing(self):
        home = Path(self.factory.home)
        home.mkdir(parents=True, exist_ok=True)
        before = sorted(p.name for p in home.rglob("*"))
        scaling_chat.answer(self.factory, "can it scale?", None, "developer")
        self.assertEqual(sorted(p.name for p in home.rglob("*")), before)


if __name__ == "__main__":
    unittest.main()
