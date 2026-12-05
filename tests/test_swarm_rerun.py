"""Re-run a lane from the Swarm (M-144, FR-SWM2-AC-11): a pipeline record's automation or check runs again through its
own path and persona rules, signed and ledgered; a release, a Rihma role or a coding session says why not and where to
go; a lane with no record is never re-run. Ask Rihma proposes the same. Invented projects and records only.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import WHO, ConnectCase, ServedCase  # noqa: E402

from kernel import automations as au  # noqa: E402
from kernel import automations_run, run_events, swarm_ops_chat, swarm_rerun  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

AUTOMATION = {"name": "Look again", "trigger": {"kind": "event", "types": ["material_added"]},
              "action": {"kind": "change", "text": "{project} saw {event}: look again"}}


class Wakes:
    def __init__(self) -> None:
        self.woken = 0

    def wake(self) -> None:
        self.woken += 1


class RerunCase(ConnectCase):
    def mark(self, kind: str, payload: dict) -> str:
        self.p.log(kind, payload)
        return str(run_events.events(self.p, kinds=(kind,))[-1]["id"])

    def automation(self) -> str:
        a = au.add(self.factory, dict(AUTOMATION, scope={"kind": "project", "projects": [self.p.pid]}), **WHO)
        return a["id"]


class Target(RerunCase):
    def test_FR_SWM2_AC_11_an_automation_and_a_check_record_say_what_runs_again(self):
        m = self.mark("automation_ran", {"id": "AU-003", "run": "AU-003-4", "outcome": "failed"})
        t = swarm_rerun.target(self.p, "au:AU-003", m)
        self.assertEqual((t["kind"], t["id"], t["label"], t["of"]), ("automation", "AU-003", "Re-run automation AU-003", m))
        ci = self.mark("check_ran", {"check": "ci:build", "outcome": "failed"})
        self.assertEqual(swarm_rerun.target(self.p, "ci", ci)["label"], "Run check ci:build again")
        self.mark("check_ran", {"check": "sbom", "outcome": "passed"})
        self.assertEqual(swarm_rerun.target(self.p, "checks")["key"], "sbom")         # the newest of the lane

    def test_FR_SWM2_AC_11_a_release_a_rihma_role_a_session_and_no_record_say_why_not(self):
        rel = self.mark("release_failed", {"release": 2})
        self.assertIn("from Releases", swarm_rerun.target(self.p, "release", rel)["why_not"])
        self.assertIn("ask Rihma", swarm_rerun.target(self.p, "rihma:review")["why_not"])
        self.assertIn("resume it", swarm_rerun.target(self.p, "claude-code:1a2b3c4d")["why_not"])
        self.assertIn("no record", swarm_rerun.target(self.p, "ci")["why_not"])
        with self.assertRaises(ValueError):
            swarm_rerun.rerun(self.p, "ci", **WHO)


class Rerun(RerunCase):
    def test_FR_SWM2_AC_11_an_automation_runs_again_through_its_own_request_signed_and_ledgered(self):
        aid = self.automation()
        m = self.mark("automation_ran", {"id": aid, "run": f"{aid}-1", "outcome": "ok"})
        wakes = Wakes()
        out = swarm_rerun.rerun(self.p, f"au:{aid}", m, scheduler=wakes, **WHO)
        self.assertEqual((out["kind"], out["of"], wakes.woken), ("automation", m, 1))
        req = automations_run._requests(self.factory, aid, False)        # the scheduler's next tick takes it
        self.assertEqual([(r["person"], r["project"]) for r in req], [("Dana Example", self.p.pid)])
        rec = self.p.ledger().of_kind("swarm_rerun")[-1]["event"]["payload"]
        self.assertEqual((rec["lane"], rec["of"], rec["person"], rec["persona"]),
                         (f"au:{aid}", m, "Dana Example", "developer"))

    def test_FR_SWM2_AC_11_a_check_runs_again_through_the_checks_own_path(self):
        cstore.enable(self.p, "sbom", every="1d", **WHO)
        m = self.mark("check_ran", {"check": "sbom", "outcome": "passed"})
        out = swarm_rerun.rerun(self.p, "checks", m, **WHO)
        self.assertEqual((out["kind"], out["of"]), ("check", m))
        self.assertIn("sbom ran again", out["said"])
        self.assertEqual(len(self.p.ledger().of_kind("swarm_rerun")), 1)

    def test_FR_SWM2_AC_11_refused_without_a_person_or_with_a_persona_the_check_refuses(self):
        cstore.enable(self.p, "sbom", every="1d", **WHO)
        m = self.mark("check_ran", {"check": "sbom", "outcome": "passed"})
        with self.assertRaises(DecisionRefused):
            swarm_rerun.rerun(self.p, "checks", m, person="bot", persona="developer")
        with self.assertRaises((ValueError, DecisionRefused, cstore.ChecksRefused)):
            swarm_rerun.rerun(self.p, "checks", m, person="Dana Example", persona="end_user")
        self.assertEqual(self.p.ledger().of_kind("swarm_rerun"), [])

    def test_FR_SWM2_AC_11_ask_rihma_proposes_the_rerun_with_what_runs(self):
        aid = self.automation()
        self.mark("automation_ran", {"id": aid, "run": f"{aid}-1", "outcome": "failed"})
        a = swarm_ops_chat.answer(self.factory, f"re-run {aid}", self.p, "developer")
        self.assertEqual(a["propose"][0]["args"]["op"], "rerun_lane")
        self.assertEqual(a["propose"][0]["args"]["lane"], f"au:{aid}")
        self.assertIn(f"Re-run automation {aid}", a["answer"])
        again = swarm_ops_chat.answer(self.factory, f"run automation {aid} again", self.p, "developer")
        self.assertEqual(again["propose"][0]["args"]["op"], "rerun_lane")
        self.assertEqual(again["propose"][0]["args"]["lane"], f"au:{aid}")
        why = swarm_ops_chat.answer(self.factory, "re-run the release lane", self.p, "developer")
        self.assertTrue(why["answer"].startswith("Not re-run"), why["answer"])
        self.assertEqual(why["propose"], [])
        why2 = swarm_ops_chat.answer(self.factory, "why can't I re-run the release?", self.p, "developer")
        self.assertTrue(why2 and why2["answer"].startswith("Not re-run"), why2)
        self.assertEqual(why2["propose"], [])


class RerunRoute(ServedCase):
    def test_FR_SWM2_AC_11_the_routes_read_what_runs_and_re_run_it_signed(self):
        cstore.enable(self.p, "sbom", every="1d", **WHO)
        self.p.log("check_ran", {"check": "sbom", "outcome": "passed"})
        m = str(run_events.events(self.p, kinds=("check_ran",))[-1]["id"])
        status, out = self.call("GET", f"/api/projects/{self.p.pid}/swarm/rerun?lane=checks&mark={m}")
        self.assertEqual((status, out["kind"]), (200, "check"), out)
        status, out = self.call("POST", f"/api/projects/{self.p.pid}/swarm/rerun", {"lane": "checks", "mark": m,
                                                                                   **WHO})
        self.assertEqual(status, 200, out)
        status, out = self.call("POST", f"/api/projects/{self.p.pid}/swarm/rerun", {"lane": "checks", "mark": m,
                                                                                   "person": "bot",
                                                                                   "persona": "developer"})
        self.assertEqual(status, 403, out)
        self.p.log("automation_ran", {"id": "AU-999", "run": "AU-999-1", "outcome": "failed"})
        status, out = self.call("POST", f"/api/projects/{self.p.pid}/swarm/rerun", {"lane": "au:AU-999", **WHO})
        self.assertEqual(status, 404, out)


if __name__ == "__main__":
    import unittest

    unittest.main()
