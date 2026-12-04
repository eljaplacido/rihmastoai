"""Insights from elsewhere arrive unvetted, de-duplicated and attributed (FR-INS3): a folder feed read now and by
its automation, every de-duplication branch, a feed that cannot be read is not measured (never zero), and the
command line does what the cockpit does, signed.

A home with two projects and a folder of notes (tests/insight_import_fixture.py); no real machine or service."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insight_import_fakes as fakes  # noqa: E402
from insight_import_fixture import DEV, IT, OWNER, InsightCase, strings, tree  # noqa: E402

from kernel import automations, cli, modules  # noqa: E402
from kernel.insight_import import FeedRefused, collect, feeds, inbox, vet, view  # noqa: E402


class FolderFeedTest(InsightCase):
    def test_FR_INS3_AC_1_a_folder_feed_keeps_items_in_one_shape_masked_attributed_and_refuses_with_why(self):
        before_folder = tree(self.notes)
        before_repo = tree(Path(self.shop.path()))
        out = self.add_folder()
        read = out["read"]
        self.assertEqual((read["state"], read["verdict"]), ("read", "ok"))
        items = {i["title"]: i for i in inbox.items(self.shop)}
        self.assertEqual(set(items), {"Cache the price list", "Slow checkout on phones", "Rotate the shop's keys"})
        full = items["Cache the price list"]
        self.assertEqual((full["kind"], full["area"], full["severity"], full["confidence"], full["tags"]),
                         ("idea", "checkout", "medium", "high", ["performance", "checkout"]))
        self.assertEqual(full["source"]["tool"], "research-job")
        self.assertEqual(full["source"]["author"], "nightly analysis")
        self.assertEqual(full["source"]["id"], "R-17")
        self.assertEqual(full["source"]["url"], "https://reports.example.com/r/17")     # user-info dropped
        self.assertEqual(full["source"]["path"], "full.md")
        self.assertEqual(items["Slow checkout on phones"]["source"]["line"], 1)
        self.assertEqual(items["Slow checkout on phones"]["source"]["path"], "found.jsonl")
        self.assertEqual({i["state"] for i in items.values()}, {"unvetted"})
        # the secret is masked in what is kept, and nowhere in the project's records
        self.assertNotIn(fakes.SECRET, strings(inbox.doc(self.shop)))
        self.assertIn("ghp_", items["Rotate the shop's keys"]["text"])
        self.assertNotIn(fakes.SECRET, strings(self.shop.ledger().records()))
        # the unknown key dropped and counted; the nested map, the bad lines and the .txt refused or skipped, with why
        self.assertEqual(read["counts"]["dropped"], 1)
        refused = {(r["path"], r["line"]): r["why"] for r in read["refused"]}
        self.assertIn(("found.jsonl", 2), refused)
        self.assertIn(("found.jsonl", 3), refused)
        self.assertIn("nested map", refused[("odd.md", None)])
        self.assertEqual([s["path"] for s in read["skipped"]], ["readme.txt"])
        self.assertTrue(all(r["why"] for r in read["refused"] + read["skipped"]))
        # the ledger holds ids and counts only: no path, no words
        added, done = self.events(self.shop, "insight_feed_added"), self.events(self.shop, "insight_feed_read")
        self.assertEqual(len(added), 1)
        self.assertEqual(done[0]["new"], 3)
        logged = strings(added + done)
        for word in (str(self.notes), "notes", "price list", "checkout", "ghp_"):
            self.assertNotIn(word, logged)
        # nothing is written to the folder or the project's own repository files
        self.assertEqual(tree(self.notes), before_folder)
        self.assertTrue(set(before_repo) <= set(tree(Path(self.shop.path()))))
        self.assertFalse(any(k.startswith("repo") for k in set(tree(Path(self.shop.path()))) - set(before_repo)))


class DeduplicationTest(InsightCase):
    def setUp(self) -> None:
        super().setUp()
        self.first = self.add_folder()["feed"]["id"]
        self.by = {i["title"]: i for i in inbox.items(self.shop)}

    def read(self, fid: str | None = None) -> dict:
        return collect.read(self.factory, self.shop.pid, fid or self.first, **DEV)["counts"]

    def test_FR_INS3_AC_2_each_de_duplication_branch_holds(self):
        # unchanged: nothing is added
        again = self.read()
        self.assertEqual((again["new"], again["updated"], again["unchanged"]), (0, 0, 3))
        # edited at its source while unvetted: updated in place (revisions 2)
        (self.notes / "full.md").write_text(fakes.NOTE_FULL.replace("a minute", "five minutes"), encoding="utf-8")
        self.assertEqual(self.read()["updated"], 1)
        item = inbox.get(self.shop, self.by["Cache the price list"]["id"])
        self.assertEqual((item["revisions"], "five minutes" in item["text"]), (2, True))
        # copied into a second feed: a duplicate whose also_from names the second feed
        second = self.tmp / "second"
        second.mkdir()
        (second / "copy.md").write_text(fakes.NOTE_FULL.replace("a minute", "five minutes").replace("R-17", "X-1"),
                                        encoding="utf-8")
        got = feeds.add(self.factory, self.shop.pid, {"kind": "folder", "label": "Other notes", "path": str(second)},
                        **DEV)
        self.assertEqual(got["read"]["counts"]["duplicates"], 1)
        self.assertEqual([a["feed"] for a in inbox.get(self.shop, item["id"])["also_from"]], [got["feed"]["id"]])
        # re-worded slightly: new, with likely_duplicate_of its twin
        (second / "reworded.jsonl").write_text(json.dumps(
            {"title": "Slow checkout on phones", "text": "Checkout takes 4 s on a phone today.", "id": "w-1"}) + "\n",
            encoding="utf-8")
        counts = collect.read(self.factory, self.shop.pid, got["feed"]["id"], **DEV)["counts"]
        self.assertEqual(counts["new"], 1)
        reworded = inbox.get(self.shop, counts["items"][0])
        self.assertEqual(reworded["likely_duplicate_of"], self.by["Slow checkout on phones"]["id"])
        self.assertEqual([i["id"] for i in inbox.items(self.shop, state="duplicate")], [reworded["id"]])

    def test_FR_INS3_AC_2_dismissed_stays_out_and_an_open_change_is_named(self):
        keys = self.by["Rotate the shop's keys"]["id"]
        vet.dismiss(self.factory, self.shop.pid, [keys], reason="not_true", note="", **DEV)
        # the dismissed one copied into a second feed: dismissed again, no new item
        second = self.tmp / "second"
        second.mkdir()
        (second / "again.md").write_text(fakes.NOTE_PLAIN, encoding="utf-8")
        got = feeds.add(self.factory, self.shop.pid, {"kind": "folder", "label": "Other", "path": str(second)}, **DEV)
        self.assertEqual((got["read"]["counts"]["dismissed_again"], got["read"]["counts"]["new"]), (1, 0))
        # a dismissed item edited at its source stays dismissed and adds no item
        (self.notes / "plain.md").write_text(fakes.NOTE_PLAIN.replace("rotated", "rotated today"), encoding="utf-8")
        counts = self.read()
        self.assertEqual((counts["dismissed_again"], counts["new"]), (1, 0))
        self.assertEqual(inbox.get(self.shop, keys)["state"], "dismissed")
        # one whose text matches an open change card names that card
        from kernel.change import submit

        card = submit(self.shop, persona="developer", person="Dana Developer",
                      text="Add a dark theme to the shop so evening shoppers can read the pages")
        (self.notes / "dark.md").write_text("---\ntitle: Dark theme\n---\nAdd a dark theme to the shop so evening "
                                            "shoppers can read the pages\n", encoding="utf-8")
        counts = self.read()
        self.assertEqual(inbox.get(self.shop, counts["items"][0])["likely_duplicate_of"], card["id"])
        self.assertEqual(len(inbox.items(self.shop)), 4)


class AutomationTest(InsightCase):
    def test_FR_INS3_AC_6_an_unreadable_feed_is_not_measured_never_failed_and_keeps_its_last_counts(self):
        out = self.add_folder()
        fid, aid = out["feed"]["id"], out["feed"]["automation"]
        a = automations.get(self.factory, aid)
        self.assertEqual(a["action"]["kind"], "collect_insights")
        first = feeds.handle(self.factory, a, {"project": None}, None)
        self.assertEqual(first["outcome"], "done", first)
        import shutil

        shutil.rmtree(self.notes)
        second = feeds.handle(self.factory, a, {"project": None}, None)
        self.assertEqual(second["outcome"], "not_measured", second)
        self.assertNotEqual(second["outcome"], "failed")
        self.assertIn("not read now", second["detail"])
        row = next(f for f in view.project_view(self.factory, self.shop.pid)["feeds"] if f["id"] == fid)
        self.assertEqual(row["read"]["state"], "not_read_now")
        self.assertEqual(row["read"]["read_at"], out["feed"]["last"]["read_at"])     # the previous read's time kept
        self.assertEqual(row["read"]["counts"]["unchanged"], 3)                     # and its counts, never zero
        self.assertNotIn("0 new", row["read"]["said"])
        nm = view.project_view(self.factory, self.shop.pid)["not_measured"]
        self.assertTrue(any(fid in n["what"] and n["how"] for n in nm), nm)
        # stopping pauses its automation and keeps its items; adding it again resumes the same automation
        feeds.stop(self.factory, self.shop.pid, fid, **DEV)
        self.assertEqual(automations.get(self.factory, aid)["state"], "paused")
        self.assertEqual(len(inbox.items(self.shop)), 3)
        with self.assertRaises(FeedRefused):
            collect.read(self.factory, self.shop.pid, fid, **DEV)
        fakes.write_notes(self.notes)
        again = self.add_folder()
        self.assertEqual((again["feed"]["id"], again["feed"]["automation"]), (fid, aid))
        self.assertEqual(automations.get(self.factory, aid)["state"], "active")


def run_cli(home: Path, *args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(["--home", str(home), *args])
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


class CliTest(InsightCase):
    def who(self, w: dict) -> list[str]:
        return ["--person", w["person"], "--persona", w["persona"]]

    def test_FR_INS3_AC_9_the_command_line_does_what_the_cockpit_does_signed(self):
        home, pid = self.factory.home, self.shop.pid
        code, out, err = run_cli(home, "insights-in", "add", pid, "--kind", "folder", "--path", str(self.notes),
                                 "--label", "Notes", *self.who(DEV))
        self.assertEqual(code, 0, err)
        fid = json.loads(out)["feed"]["id"]
        self.assertEqual(run_cli(home, "insights-in", "read", pid, fid, *self.who(DEV))[0], 0)
        code, out, _ = run_cli(home, "insights-in", "list", "--project", pid, "--json")
        self.assertEqual((code, json.loads(out)["counts"]["unvetted"]), (0, 3))
        code, out, _ = run_cli(home, "insights-in", "list", "--project", pid)
        self.assertIn("3 to vet", out)
        code, out, _ = run_cli(home, "insights-in", "list")
        self.assertIn(pid, out)
        paste = self.tmp / "one.md"
        paste.write_text("---\ntitle: Gift cards\n---\nShoppers ask for gift cards.\n", encoding="utf-8")
        code, out, err = run_cli(home, "insights-in", "import", pid, "--file", str(paste), *self.who(OWNER))
        self.assertEqual(code, 0, err)
        new = json.loads(out)["counts"]["items"]
        ids = [i["id"] for i in inbox.items(self.shop, state="unvetted")]
        code, out, err = run_cli(home, "insights-in", "accept", pid, new[0], "--as", "question", *self.who(OWNER))
        self.assertEqual(code, 0, err)
        self.assertEqual(len(json.loads(out)["accepted"]), 1)
        rest = [i for i in ids if i != new[0]]
        code, out, err = run_cli(home, "insights-in", "dismiss", pid, rest[0], "--reason", "not_now", *self.who(DEV))
        self.assertEqual((code, json.loads(out)["dismissed"]), (0, [rest[0]]), err)
        code, out, _ = run_cli(home, "insights-in", "feeds", pid)
        self.assertEqual(code, 0)
        # a missing signature, and a persona the act is not theirs: one line and exit 2
        code, _, err = run_cli(home, "insights-in", "dismiss", pid, rest[1], "--reason", "not_now", "--person", "",
                               "--persona", "developer")
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("rihmasto insights-in dismiss: "), err)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.team()
        code, _, err = run_cli(home, "insights-in", "add", "_factory", "--kind", "push", *self.who(DEV))
        self.assertEqual(code, 2)
        self.assertIn("it's act", err)
        code, out, err = run_cli(home, "insights-in", "stop", pid, fid, *self.who(IT))
        self.assertEqual(code, 0, err)

    def test_FR_INS3_AC_9_parity_tables_name_every_control_and_command(self):
        from kernel import parity_areas
        from kernel.insight_import import CONTROLS, WRITE_COMMANDS

        for control in CONTROLS:
            self.assertTrue(control in parity_areas.READS or control in parity_areas.CHAT, control)
        for command in WRITE_COMMANDS:
            self.assertIn(command, parity_areas.CLI_ROUTES)
        chat_ops = {v[1] for k, v in parity_areas.CHAT.items() if k.startswith("insights_in") and v[0] == "op"}
        from kernel.assistant_ops import OPS

        self.assertTrue(chat_ops <= set(OPS), chat_ops - set(OPS))

    def test_FR_INS3_AC_9_the_change_module_off_refuses_the_writes_and_never_the_reads(self):
        self.add_folder()
        modules.set_modules(self.shop, person="Ilkka IT", persona="it", preset="spec_only")
        self.assertNotIn("change", modules.enabled(self.shop))
        with self.assertRaises(modules.ModuleOff):
            modules.require_route(self.factory, "post_insights_accept", self.shop.pid)
        code, _, err = run_cli(self.factory.home, "insights-in", "dismiss", self.shop.pid, "IN-0001", "--reason",
                               "not_now", *self.who(DEV))
        self.assertEqual(code, 2, err)
        code, out, _ = run_cli(self.factory.home, "insights-in", "list", "--project", self.shop.pid, "--json")
        self.assertEqual((code, json.loads(out)["counts"]["unvetted"]), (0, 3))


if __name__ == "__main__":
    unittest.main()
