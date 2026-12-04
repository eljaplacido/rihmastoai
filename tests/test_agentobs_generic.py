"""FR-OBS2: Agent sessions without a product-specific mapping.

With no external service set, the view reads Rihmasto's own intake, attributed by folder; step sections are measured
from step-level events only and say which machine read only a summary. Whether a repository reports is read from
generic markers; IT alone sets the markers, the annotation key and the note; every "how" is Rihmasto's own setup;
an external service set by IT is still read as before; no product-specific string is anywhere in the code or docs.
Every machine, project, person and step here is made up; nothing reaches beyond this computer.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from agentobs_hub_stub import PROJECT, HubStub  # noqa: E402
from devlive_fakes import event, machine  # noqa: E402
from test_agentobs import DEV, IT, ObsCase, attached, git, turn_on  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import agentobs, assistant, devlive, devlive_contract, devlive_store, ide_connect  # noqa: E402
from kernel.agentobs import feeds, mapping, snapshot  # noqa: E402
from kernel.agentobs.intake_source import IntakeHub  # noqa: E402
from kernel.agentobs.view import build  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
# Built from pieces so this file never matches itself (FR-OBS2-AC-5).
FORBIDDEN = ["cockpit" + ".io/project-id", "cockpit" + "-hook", "plugins/" + "cockpit.js", "npm run " + "cockpit",
             "hub" + ":dev", "COCKPIT" + "_HUB_TOKEN"]


def stamp(seconds_ago: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - seconds_ago))


def keep(factory, name: str, events: list[dict], source: str, pid: str, person: str = "Aino Example") -> None:
    """Events kept in a machine's buffer as the intake keeps them (checked, scoped to the project)."""
    now = time.time()
    recs = []
    for raw in events:
        rec = devlive_contract.normalise(raw, machine=name, person=person, source=source, now=now)
        rec.pop("dropped", None)
        recs.append(rec | {"scope": [pid]})
    devlive_store.add(factory, name, recs, now=now)
    devlive.clear_cache()


def step_session(sid: str, cwd: str, *, read_first: bool, fail_then_fix: bool = False, minutes: int = 30) -> list:
    """One session reported step by step (as OpenTelemetry or rihma_dev_report does)."""
    t = minutes * 60
    out = [event(stamp(t), "session.started", session=sid, cwd=cwd)]
    if read_first:
        out.append(event(stamp(t - 10), "tool.completed", session=sid, cwd=cwd, tool="Read", files=["AGENTS.md"]))
    if fail_then_fix:
        out.append(event(stamp(t - 20), "tool.failed", session=sid, cwd=cwd, tool="Edit", files=["app/cart.py"]))
    out += [event(stamp(t - 30), "tool.completed", session=sid, cwd=cwd, tool="Edit", files=["app/cart.py"]),
            event(stamp(t - 40), "tool.completed", session=sid, cwd=cwd, tool="Bash", target="pytest -q"),
            event(stamp(t - 50), "session.ended", session=sid, cwd=cwd)]
    for e in out:
        e["agent"]["reporter"] = "step"
    return out


def probe_session(sid: str, cwd: str) -> list:
    """One session read by the probe: a summary of the session, the files it touched."""
    out = [event(stamp(600), "session.started", session=sid, cwd=cwd, harness="aider"),
           event(stamp(500), "file.changed", session=sid, cwd=cwd, harness="aider", files=["app/cart.py"])]
    for e in out:
        e["agent"]["reporter"] = "probe"
    return out


class GenericCase(ObsCase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.tmp / "agents-home")})
        env.start()
        self.addCleanup(env.stop)
        devlive.clear_cache()
        self.p, self.folder = self.attached()
        turn_on(self.p)
        self.here = devlive.this_name(self.factory)
        machine(self.factory, "build-server")

    def seed(self, *, steps: bool = True) -> None:
        cwd = str(self.folder)
        if steps:
            events = (step_session("s-1", cwd, read_first=True, fail_then_fix=True)
                      + step_session("s-2", cwd, read_first=False) + step_session("s-3", cwd, read_first=True))
            keep(self.factory, self.here, events, "mcp", self.p.pid)
        keep(self.factory, "build-server", probe_session("p-1", "/home/dev/src/checkout"), "ssh", self.p.pid)


class IntakeSourceTest(GenericCase):
    def test_FR_OBS2_AC_1_with_no_external_service_the_view_reads_the_intake_attributed_by_folder(self):
        self.seed()
        v = build(self.factory, self.p, persona="developer")
        self.assertEqual((v["source"], v["hub"]["configured"], v["mapping"]), ("intake", False, None))
        self.assertIn("attributed by folder", v["attributed"])
        sec = v["sections"]
        self.assertEqual((sec["sessions"]["count"], sec["sessions"]["totals"]), (4, {"opencode": 3, "aider": 1}))
        self.assertTrue(sec["rework"]["measured"])                              # any reading: four sessions
        self.assertEqual((sec["rework"]["files"][0]["file"], sec["rework"]["files"][0]["sessions"]),
                         ("app/cart.py", 4))
        self.assertIn("three or more sessions", sec["rework"]["basis"])
        self.assertTrue(sec["failures"]["measured"])                            # step-level only
        self.assertEqual((sec["failures"]["recovered_failures"], sec["failures"]["blocked_failures"]), (1, 0))
        self.assertTrue(sec["governance"]["measured"])
        self.assertEqual((sec["governance"]["sessions_contract_first"], sec["governance"]["sessions_touching_code"]),
                         (2, 3))
        self.assertTrue(sec["trajectory"]["measured"])
        self.assertEqual(sec["trajectory"]["sessions_measured"], 3)
        for name in ("failures", "governance", "trajectory"):
            self.assertIn("build-server", sec[name].get("summary_not_measured") or "", name)
        self.assertFalse(sec["chain"]["measured"])
        self.assertIn("the intake is a working buffer, not a hash-chained record", sec["chain"]["why"])
        rows = {r["session_id"]: r for r in v["sessions"]}
        self.assertEqual(rows["p-1"]["contract_first"], None)                    # a summary: nothing said
        self.assertEqual(v["hub"]["ui"], f"#/p/{self.p.pid}/devlive")
        asked = assistant.ask(self.factory, "How are the agent sessions going?", persona="developer",
                              project_id=self.p.pid)
        self.assertIn("build-server", asked["answer"])

    def test_FR_OBS2_AC_1_a_summary_reading_measures_sessions_and_rework_and_names_the_machine_for_the_rest(self):
        self.seed(steps=False)
        sec = build(self.factory, self.p, persona="it")["sections"]
        self.assertTrue(sec["sessions"]["measured"])
        for name in ("failures", "governance", "trajectory"):
            self.assertFalse(sec[name]["measured"], name)
            self.assertIn("not measured", "not measured: " + sec[name]["why"])
            self.assertIn("build-server's reading is a summary per session (the probe), not each step",
                          sec[name]["why"])
            self.assertIn("relay token", sec[name]["how"])

    def test_FR_OBS2_AC_1_a_step_of_a_harness_read_here_is_a_step_never_a_second_lane(self):
        ev = event(stamp(60), "tool.completed", session="cc-1", harness="claude-code", cwd=str(self.folder),
                   tool="Edit", files=["app/cart.py"])
        now = time.time()
        rec = devlive_contract.normalise(ev, machine=self.here, person="Aino Example", source="otlp", now=now)
        rec.pop("dropped", None)
        devlive_store.add(self.factory, self.here, [rec | {"scope": [self.p.pid], "steps_only": True}], now=now)
        devlive.clear_cache()
        self.assertEqual(devlive.attributed(self.factory, self.here, here=True, now=now), [])
        hub = IntakeHub(self.factory, self.p)
        self.assertTrue(all(r["session_id"] != "cc-1" for r in hub.sessions()))    # its transcripts' lane only

    def test_FR_OBS2_AC_1_ask_rihma_answers_from_the_intake_with_the_next_step_never_no_hub(self):
        self.seed(steps=False)
        out = assistant.ask(self.factory, "How are the agent sessions going?", persona="developer",
                            project_id=self.p.pid)
        self.assertNotIn("No agent observability hub", out["answer"])
        self.assertIn("Read from Rihmasto's intake", out["answer"])
        self.assertIn("Not measured: failures", out["answer"])
        self.assertIn("relay token", out["answer"])
        snap = snapshot.record(self.factory, self.p, person=DEV, persona="developer")
        self.assertEqual((snap["source"], snap["hub_project"], snap["sessions"]), ("intake", None, 1))


class MarkersTest(GenericCase):
    def test_FR_OBS2_AC_2_markers_are_found_by_name_or_settings_key_only_and_nothing_else(self):
        inst = mapping.instrumentation(self.p)
        self.assertEqual([m["kind"] for m in inst["markers"]], ["otel-claude-code", "otel-codex"])
        self.assertNotIn("rihmasto.example.com", json.dumps(inst))              # keys only, never a value
        ide_connect.add_live_hooks(self.folder, self.p)                         # Rihmasto's own live hooks
        (self.folder / "tools").mkdir()
        (self.folder / "tools" / "telemetry.yml").write_text("on: true\n", encoding="utf-8")
        agentobs.set_settings(self.factory, person=IT, persona="it", markers=["tools/telemetry.yml", "nope.txt"])
        kinds = [m["kind"] for m in mapping.instrumentation(self.p)["markers"]]
        self.assertEqual(kinds, ["rihmasto-hooks", "otel-claude-code", "otel-codex", "it:tools/telemetry.yml"])
        bare, _ = attached(self.factory, self.tmp / "bare", hooks=False)
        self.assertEqual(mapping.instrumentation(bare)["markers"], [])            # none: not instrumented
        self.assertFalse(mapping.instrumentation(bare)["instrumented"])

    def test_FR_OBS2_AC_2_only_it_sets_the_markers_annotation_and_note_signed_and_recorded(self):
        with self.assertRaisesRegex(DecisionRefused, "IT does"):
            agentobs.set_settings(self.factory, person=DEV, persona="developer", markers=["a.json"])
        for bad in (["../x"], ["/etc/passwd"], [f"m{i}.json" for i in range(21)]):
            with self.assertRaises(ValueError):
                agentobs.set_settings(self.factory, person=IT, persona="it", markers=bad)
        with self.assertRaisesRegex(ValueError, "domain/name"):
            agentobs.set_settings(self.factory, person=IT, persona="it", annotation="Not A Key")
        with self.assertRaisesRegex(ValueError, "300"):
            agentobs.set_settings(self.factory, person=IT, persona="it", note="x" * 301)
        s = agentobs.set_settings(self.factory, person=IT, persona="it", markers="a.json, tools/b.yml",
                                  annotation="example.org/service", note="Ask IT for the service's address")
        self.assertEqual((s["markers"], s["annotation"], s["note"], s["url"], s["scope"]),
                         (["a.json", "tools/b.yml"], "example.org/service", "Ask IT for the service's address",
                          None, "platform-wide"))
        rec = factory_project(self.factory).ledger().of_kind("agentobs_settings_set")[-1]["event"]["payload"]
        self.assertEqual((rec["markers"], rec["annotation"], rec["person"], rec["persona"]),
                         (["a.json", "tools/b.yml"], "example.org/service", IT, "it"))
        (self.folder / "catalog-info.yaml").write_text("metadata:\n  annotations:\n    example.org/service: "
                                                       "acme/pinned\n", encoding="utf-8")
        self.assertEqual(mapping.candidates(self.p)[0], {"id": "acme/pinned",
                                                         "from": "the example.org/service annotation in "
                                                                 "catalog-info.yaml"})
        self.assertEqual(git(self.folder, "status", "--porcelain").count("catalog-info"), 1)   # ours, by the test

    def test_FR_OBS2_AC_2_ask_rihma_proposes_its_settings_to_it_and_tells_others_it_sets_them(self):
        q = "Set the marker files to tools/telemetry.yml and .agent/report.json and the annotation key " \
            "example.org/service"
        out = assistant.ask(self.factory, q, persona="it", project_id=self.p.pid)
        self.assertEqual([x["action"] for x in out["propose"]], ["agentobs_settings"])
        self.assertEqual(out["propose"][0]["args"], {"annotation": "example.org/service",
                                                     "markers": ["tools/telemetry.yml", ".agent/report.json"]})
        self.assertIsNone(agentobs.settings(self.factory)["at"])                  # proposed, never applied
        out = assistant.ask(self.factory, q, persona="developer", project_id=self.p.pid)
        self.assertEqual(out["propose"], [])
        self.assertIn("IT sets", out["answer"])


class HowTest(GenericCase):
    def test_FR_OBS2_AC_3_every_how_is_rihmastos_own_setup_or_its_own_note(self):
        v = build(self.factory, self.p, persona="it")                            # an empty intake
        hows = [s["how"] for s in v["sections"].values() if not s["measured"]]
        self.assertTrue(hows)
        steps = " ".join(x["command"] + x["label"] for x in v["instrumentation"]["steps"])
        for text in [*hows, steps]:
            self.assertFalse([f for f in FORBIDDEN if f in text], text)
        self.assertTrue(all(any(w in h for w in ("relay", "Connect it", "OpenTelemetry", "IT", "intake"))
                            for h in hows), hows)
        self.assertIn("/i/v1/logs", steps)
        agentobs.set_settings(self.factory, url="http://127.0.0.1:9", person=IT, persona="it",
                              note="Our service: request access in the IT portal")
        v = build(self.factory, self.p, persona="it")                            # nothing answers there
        self.assertIn("IT", v["sections"]["sessions"]["how"])
        self.assertEqual(v["instrumentation"]["steps"][-1]["command"], "Our service: request access in the IT portal")


class ExternalTest(GenericCase):
    def test_FR_OBS2_AC_4_an_external_service_is_still_read_and_the_feeds_read_the_intake_without_one(self):
        self.seed()
        self.assertEqual(feeds.check_result(self.factory, self.p)["verdict"], "passed")   # the intake: recovered
        usage = feeds.insight_tiles(self.factory, "usage", pid=self.p.pid, window="all")[0]
        self.assertEqual(usage["value"], 4)
        self.assertTrue(feeds.observed(self.factory, self.p))
        with HubStub() as stub:
            agentobs.set_settings(self.factory, url=stub.url, person=IT, persona="it")
            self.assertIsNone(feeds.observed(self.factory, self.p))              # external, not mapped
            mapping.map_project(self.p, PROJECT, person=DEV, persona="developer")
            v = build(self.factory, self.p, persona="developer")
            self.assertTrue(stub.requests)
        self.assertEqual((v["source"], v["hub"]["configured"], v["sections"]["sessions"]["count"]),
                         ("external", True, 5))
        self.assertTrue(v["sections"]["chain"]["valid"])


class RoutesTest(CockpitTestCase):
    def test_FR_OBS2_AC_2_the_settings_route_takes_markers_annotation_and_note_from_it_only(self):
        if shutil.which("git") is None:
            self.skipTest("git is needed for an attached repository")
        p, _ = attached(self.factory, self.tmp)
        turn_on(p)
        body = {"markers": ["tools/telemetry.yml"], "annotation": "example.org/service", "note": "Ask IT"}
        status, out, _ = self.call("PUT", "/api/agent-observability", body | {"person": DEV, "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("PUT", "/api/agent-observability", body | {"person": IT, "persona": "it"})
        self.assertEqual(status, 200, out)
        self.assertEqual((out["settings"]["markers"], out["settings"]["annotation"], out["source"], out["scope"]),
                         (["tools/telemetry.yml"], "example.org/service", "intake", "platform-wide"))
        status, out, _ = self.call("PUT", "/api/agent-observability", {"markers": "x", "person": IT, "persona": "it"})
        self.assertEqual(status, 400, out)
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/agent-sessions?persona=developer")
        self.assertEqual((status, out["source"]), (200, "intake"))


class ForbiddenTest(ObsCase):
    def test_FR_OBS2_AC_5_no_product_specific_string_is_in_the_code_or_docs_and_the_guide_is_generic(self):
        found = []
        for top in ("kernel", "cockpit", "docs", "tests"):
            for path in (REPO / top).rglob("*"):
                if path.suffix not in (".py", ".js", ".md", ".json", ".html", ".css", ".txt") or not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                found += [(str(path.relative_to(REPO)), f) for f in FORBIDDEN if f in text]
        self.assertEqual(found, [])
        guide = (REPO / "docs" / "guides" / "agent-observability.md").read_text(encoding="utf-8")
        for words in ("Connect it", "OpenTelemetry", "/i/v1/logs", "relay", "rihma_dev_report", "attributed by folder",
                      "marker"):
            self.assertIn(words, guide)
