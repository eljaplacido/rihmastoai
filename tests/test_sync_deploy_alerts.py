"""Deploy sync alerts and their push (FR-SYN1): a failing environment and one behind the latest release become live
sync alerts beside the IDE, CI and people-in-the-loop ones; not measured never does; a new alert is recorded once,
a cleared one once, and a critical one is pushed to the notice sinks that serve it, a warning never."""

from __future__ import annotations

import http.client
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import agent_drift, events, kept_answers, relay, sync_alert_push, sync_deploy_alerts  # noqa: E402

NOT_MEASURED = {"measured": False, "sessions": [], "cannot_see": []}


def row(env: str, state: str, *, release: int | None = None, revision: str | None = None,
        note: str = "", road: str = "container-app") -> dict:
    out = {"environment": env, "state": state, "note": note, "health": {}, "details": {"road": road}}
    if release is not None:
        out["last_delivery"] = {"release": release, "revision": revision}
    return out


def view(*rows: dict) -> dict:
    return {"groups": {"deployed": list(rows)}}


LATEST = {"release": 7, "rev12": "abcdef123456", "state": "delivered"}


class DeploySyncTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        kept_answers.forget_all()
        self.addCleanup(kept_answers.forget_all)
        self.p = self.new(title="Shop")
        for target, value in (("kernel.agent_drift._safe_local", NOT_MEASURED),
                              ("kernel.agent_drift._safe_wip", {"measured": False})):
            patcher = mock.patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def deploy(self, *rows: dict, latest: dict | None = None):
        return mock.patch("kernel.destinations.view", return_value=view(*rows)), \
            mock.patch("kernel.deliver.latest_release", return_value=LATEST if latest is None else latest)

    def alerts_for(self, *rows: dict, latest: dict | None = None) -> list[dict]:
        a, b = self.deploy(*rows, latest=latest)
        with a, b:
            return sync_deploy_alerts.project_alerts(self.p)

    def test_FR_SYN1_AC_1_failing_environment_is_a_critical_blocking_deploy_alert(self) -> None:
        got = self.alerts_for(row("production", "failing", note="the health probe answered 503"))
        self.assertEqual(len(got), 1)
        a = got[0]
        self.assertEqual((a["severity"], a["category"], a["blocking"]), ("critical", "deploy", True))
        self.assertIn("Production on container-app is failing in Shop", a["title"])
        self.assertEqual(a["detail"], "the health probe answered 503")
        self.assertEqual(a["route"], f"#/p/{self.p.pid}/destinations")
        self.assertEqual(a["control"], "destinations_check")
        self.assertIn("operations", a["personas"])
        self.assertTrue(a["ask_prompt"].startswith("[UI focus"))

    def test_FR_SYN1_AC_2_environment_behind_latest_release_is_a_warning(self) -> None:
        got = self.alerts_for(row("staging", "healthy", release=5, revision="0123456789ab"))
        self.assertEqual([(a["severity"], a["category"], a["blocking"]) for a in got],
                         [("warning", "deploy_drift", False)])
        self.assertIn("release 5", got[0]["title"])
        self.assertIn("behind release 7", got[0]["title"])
        same = self.alerts_for(row("staging", "healthy", release=7, revision="abcdef123456"))
        self.assertEqual(same, [], "an environment on the latest release is in sync")
        failed = self.alerts_for(row("staging", "healthy", release=5, revision="x"),
                                 latest=LATEST | {"state": "failed"})
        self.assertEqual(failed, [], "a failed latest release is not one an environment should run")

    def test_FR_SYN1_AC_3_not_measured_planned_or_no_roads_give_no_alert(self) -> None:
        self.assertEqual(self.alerts_for(row("production", "not_measured"), row("test", "planned"),
                                         row("dev", "configured")), [])
        self.assertEqual(self.alerts_for(), [])
        with mock.patch("kernel.destinations.view", side_effect=OSError("unreadable")):
            self.assertEqual(sync_deploy_alerts.project_alerts(self.p), [])

    def test_FR_SYN1_AC_4_investigate_sync_carries_deploy_alerts(self) -> None:
        a, b = self.deploy(row("production", "failing", note="down"), row("staging", "delivered", release=6,
                                                                          revision="r6"))
        with a, b:
            data = agent_drift.investigate_sync(self.factory, self.p, solo=False)
        cats = sorted(x["category"] for x in data["alerts"])
        self.assertEqual(cats, ["deploy", "deploy_drift"])
        self.assertEqual(data["critical_count"], 1)
        self.assertEqual(data["by_project"][self.p.pid]["count"], 2)
        self.assertEqual(data["by_project"][self.p.pid]["worst"], "critical")

    def kinds(self) -> list[tuple[str, dict]]:
        return [(r["event"]["kind"], r["event"]["payload"]) for r in self.p.ledger().records()
                if str(r["event"]["kind"]).startswith("sync_alert")]

    def test_FR_SYN1_AC_5_raised_and_cleared_are_recorded_once_with_ids_only(self) -> None:
        stand_in = mock.Mock(return_value=200)
        failing = row("production", "failing", note="secret-free note")
        a, b = self.deploy(failing)
        with a, b:
            first = sync_alert_push.round(self.factory, environ={}, post=stand_in)
            again = sync_alert_push.round(self.factory, environ={}, post=stand_in)
        self.assertEqual(first["raised"], 1)
        self.assertEqual(again["raised"], 0, "an alert still there is not raised again")
        raised = [p for k, p in self.kinds() if k == "sync_alert_raised"]
        self.assertEqual(len(raised), 1)
        self.assertEqual(raised[0]["category"], "deploy")
        self.assertEqual(raised[0]["environment"], "production")
        self.assertNotIn("title", raised[0])
        self.assertNotIn("detail", raised[0])
        kept_answers.forget_all()
        a, b = self.deploy()
        with a, b:
            gone = sync_alert_push.round(self.factory, environ={}, post=stand_in)
            sync_alert_push.round(self.factory, environ={}, post=stand_in)
        self.assertEqual(gone["cleared"], 1)
        self.assertEqual(len([k for k, _ in self.kinds() if k == "sync_alert_cleared"]), 1)
        self.assertEqual(events.event_type("sync_alert_raised"), "rihma.sync.alert_raised")
        self.assertEqual(events.event_type("sync_alert_cleared"), "rihma.sync.alert_cleared")

    def test_FR_SYN1_AC_6_critical_is_pushed_to_serving_sinks_and_a_warning_never(self) -> None:
        relay.subscribe(self.factory, sink="teams", url_env="OPS_TEAMS_URL", personas=["operations"],
                        person="Ines Admin", persona="it")
        relay.subscribe(self.factory, sink="slack", url_env="BIZ_SLACK_URL", personas=["business_owner"],
                        person="Ines Admin", persona="it")
        posted: list[tuple[str, bytes]] = []

        def post(url: str, body: bytes, headers: dict) -> int:
            posted.append((url, body))
            return 200

        env = {"OPS_TEAMS_URL": "https://teams.example.org/hook", "BIZ_SLACK_URL": "https://slack.example.org/hook"}
        a, b = self.deploy(row("staging", "healthy", release=5, revision="r5"))
        with a, b:
            sync_alert_push.round(self.factory, environ=env, post=post)
        self.assertEqual(posted, [], "a warning is recorded, never pushed")
        kept_answers.forget_all()
        a, b = self.deploy(row("production", "failing", note="the probe answered 503"))
        with a, b:
            got = sync_alert_push.round(self.factory, environ=env, post=post)
        self.assertEqual(got["pushed"], 1)
        self.assertEqual([u for u, _ in posted], ["https://teams.example.org/hook"], "only the sink serving it")
        self.assertIn(b"Open in Rihmasto", posted[0][1])
        self.assertIn(f"#/p/{self.p.pid}/destinations".encode(), posted[0][1])
        pushed = [p for k, p in self.kinds() if k == "sync_alert_pushed"]
        self.assertEqual([(p["sink"], p["outcome"]) for p in pushed], [("teams", "delivered")])

    def test_FR_SYN1_AC_7_round_is_throttled_per_home(self) -> None:
        home = str(self.factory.home)
        sync_alert_push._last.pop(home, None)
        self.addCleanup(sync_alert_push._last.pop, home, None)
        with mock.patch("kernel.sync_alert_push.round", return_value={"projects": 1}) as ran:
            self.assertIsNone(sync_alert_push.maybe_round(self.factory, every=300),
                              "starting the cockpit writes nothing: the first round comes one interval later")
            sync_alert_push._last[home] -= 301
            self.assertEqual(sync_alert_push.maybe_round(self.factory, every=300), {"projects": 1})
            self.assertIsNone(sync_alert_push.maybe_round(self.factory, every=300))
        self.assertEqual(ran.call_count, 1)

    def teams(self, **marks) -> dict:
        sub = relay.subscribe(self.factory, sink="teams", url_env="OPS_TEAMS_URL", personas=["operations"],
                              person="Ines Admin", persona="it")
        if marks:
            relay.mark(self.factory, sub["id"], person="Ines Admin", persona="it", **marks)
        return sub

    def test_FR_SYN1_AC_10_a_calm_project_round_writes_nothing(self) -> None:
        before = len(self.p.ledger().records())
        a, b = self.deploy(row("production", "healthy", release=7, revision="abcdef123456"))
        with a, b:
            got = sync_alert_push.round(self.factory, environ={})
        self.assertEqual((got["projects"], got["raised"], got["cleared"]), (1, 0, 0))
        self.assertIsNone(self.p.read(sync_alert_push.SEEN, None), "no record of no alerts")
        self.assertFalse(self.p.path(sync_alert_push.SEEN).exists())
        self.assertEqual(len(self.p.ledger().records()), before, "a read-only round on a calm project")

    def test_FR_SYN1_AC_8_a_broken_answer_is_a_failed_push_recorded_once(self) -> None:
        self.teams()
        tg = {"configured": True, "token_env": "TG_TOKEN", "chat_id": "-100", "webhook_secret_env": None,
              "token_present": True, "webhook_ready": False}

        def broken(*_a, **_k):
            raise http.client.IncompleteRead(b"par")

        env = {"OPS_TEAMS_URL": "https://teams.example.org/hook", "TG_TOKEN": "t0k3n"}
        a, b = self.deploy(row("production", "failing", note="down"))
        with a, b, mock.patch("kernel.telegram_bot.config", return_value=tg):
            first = sync_alert_push.round(self.factory, environ=env, post=broken, telegram_post=broken)
            again = sync_alert_push.round(self.factory, environ=env, post=broken, telegram_post=broken)
        self.assertEqual((first["projects"], first["raised"], first["pushed"]), (1, 1, 0))
        self.assertEqual(again["raised"], 0, "the seen alerts were written although the push failed")
        self.assertEqual(len([k for k, _ in self.kinds() if k == "sync_alert_raised"]), 1)
        pushed = [(p["sink"], p["outcome"]) for k, p in self.kinds() if k == "sync_alert_pushed"]
        self.assertEqual(pushed, [("teams", "failed: IncompleteRead"), ("telegram", "failed: IncompleteRead")])
        self.assertNotIn("t0k3n", str(self.kinds()))

    def test_FR_SYN1_AC_9_a_project_held_in_a_sandbox_pushes_only_to_sandbox_receivers(self) -> None:
        real, sandbox = self.teams(), self.teams(sandbox=True)
        posted: list[str] = []
        env = {"OPS_TEAMS_URL": "https://teams.example.org/hook"}
        tg = {"configured": True, "token_env": "TG_TOKEN", "chat_id": "-100", "webhook_secret_env": None,
              "token_present": True, "webhook_ready": False}
        told = mock.Mock(return_value=(200, "{}"))
        a, b = self.deploy(row("production", "failing", note="down"))
        with a, b, mock.patch("kernel.autopilot._bound", return_value={"id": "run-1"}), \
                mock.patch("kernel.telegram_bot.config", return_value=tg):
            got = sync_alert_push.round(self.factory, environ=env | {"TG_TOKEN": "x"}, telegram_post=told,
                                        post=lambda url, body, headers: posted.append(url) or 200)
        self.assertEqual(got["pushed"], 1)
        self.assertEqual(len(posted), 1, "only the sandbox receiver")
        told.assert_not_called()
        pushed = {p["subscription"]: p["outcome"] for k, p in self.kinds() if k == "sync_alert_pushed"}
        self.assertEqual(pushed, {real["id"]: "held", sandbox["id"]: "delivered", "telegram": "held"})


if __name__ == "__main__":
    unittest.main()
