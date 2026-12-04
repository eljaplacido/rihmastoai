"""A followed deployment's health, drift and events (FR-DPL2 AC-1..8), and what never reaches the record of events.

Each followed deployment is one Health check (``deployment:<name>``): a reading says whether its address answers,
which commit or version runs, its latest deploy and its drift from the code line. A failure opens one incident (the
ledger sweep) that the passing run closes; offline, private or unreadable is not measured with a setup cause, which
opens none. Deploys seen go where automations, the trace and the scorecard read them. Fakes only: a server on
127.0.0.1, a fake gh, a mirror built here; a name that does not resolve is a faked connection error.
"""

import dataclasses
import json
import socket
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_fakes import PERSON, REPO, SHA, FakeGh, Site, gh_answers, github, with_history  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import (  # noqa: E402
    agent_channel,
    automations_events,
    deploy_discover,
    deploy_drift,
    deploy_events,
    deploy_follow,
    deploy_readers,
    deploy_score,
    destinations_feedback,  # noqa: E402
    fixes,
    govern_trace,
    heal_wiring,
    immune,
)
from kernel import incidents as inc  # noqa: E402
from kernel.checks import infra_targets  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

KEY = "deployment:web-prod"


class Case(FactoryTestCase):
    def setUp(self):
        super().setUp()
        deploy_discover.forget()
        self.addCleanup(deploy_discover.forget)
        self.p = self.factory.new_project("Webshop", mode="mixed", maturity="production")

    def follow(self, project=None, **fields):
        row = {"name": "web-prod", "environment": "production"} | fields
        return deploy_follow.follow(project or self.p, row, person=PERSON, persona="developer")

    def run_check(self, project=None, key=KEY):
        self.clock.advance(minutes=5)
        return cstore.run(project or self.p, key, person=PERSON, persona="developer")

    def versioned(self, site, **more):
        """Follow the site: its address, and its version address as the reader."""
        return self.follow(url=site.url("/"), private=True,
                           readers=[{"kind": "version_url", "url": site.url("/version.json")}], **more)

    def payloads(self, *kinds, project=None):
        return [r["event"]["payload"] for r in (project or self.p).ledger().of_kind(*kinds)]

    def open_incidents(self, where=KEY):
        return [i for i in inc.incidents(self.factory, pid=self.p.pid) if i["state"] not in inc.DONE
                and i["where"] == f"check:{where}"]


class ReadingTest(Case):
    def test_FR_DPL2_AC_1_up_and_three_behind_passes_with_the_drift_kept_and_the_commit_traced(self):
        shas = with_history(self, self.p, 4)
        site = Site(self)
        site.version = json.dumps({"commit": shas[0]}).encode()
        self.versioned(site)
        row = self.run_check()
        self.assertEqual(row["verdict"], "passed")
        self.assertIn("up, 200", row["summary"])
        self.assertIn(shas[0][:7], row["summary"])
        self.assertIn("3 commits behind main", row["summary"])
        self.assertEqual((row["drift"]["state"], row["drift"]["behind"], row["drift"]["source"]),
                         ("behind", 3, "local"))
        ran = self.payloads("check_ran")[-1]
        self.assertEqual(ran["commit"], shas[0][:12])
        self.assertEqual(ran["verdict"], "passed")

    def test_FR_DPL2_AC_3_a_failed_deploy_fails_naming_its_run_while_the_previous_version_still_answers(self):
        github(self)
        FakeGh(gh_answers(deploy_state="failure")).use(self)
        site = Site(self)
        self.follow(url=site.url("/"), private=True, readers=[{"kind": "gh_deployments", "environment": "production"}])
        row = self.run_check()
        self.assertEqual((row["verdict"], row["cause"]), ("failed", "deploy_failed"))
        self.assertIn("the previous version still answers", row["summary"])
        failed = [e for e in row["evidence"] if e.startswith("failed:")]
        self.assertTrue(failed)
        self.assertIn("https://github.com/owner/website/actions/runs/7", failed[0])
        self.assertIn("deployment to production: failure", failed[0])


def _dns(*_a, **_k):
    raise urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))


def _refused(*_a, **_k):
    raise urllib.error.URLError(ConnectionRefusedError(10061, "refused"))


class OfflineTest(Case):
    def test_FR_DPL2_AC_4_a_name_not_resolving_is_offline_here_unless_another_reader_answered_and_private_is_not_down(
            self):
        with mock.patch.object(deploy_readers, "_fetch", _dns):
            self.follow(url="https://shop.example.org/")
            row = self.run_check()
            self.assertEqual((row["verdict"], row["cause"]), ("not measured", "deploy_offline_here"))
            heal_wiring.sweep(self.factory)
            self.assertEqual(self.open_incidents(), [])
            github(self)
            FakeGh(gh_answers()).use(self)
            self.follow(readers=[{"kind": "gh_deployments", "environment": "production"}])
            row = self.run_check()
            self.assertEqual((row["verdict"], row["cause"]), ("failed", "deploy_down"))
        with mock.patch.object(deploy_readers, "_fetch", _refused):
            self.follow(name="intranet", url="http://10.1.2.3/", private=True)
            row = self.run_check(key="deployment:intranet")
            self.assertEqual((row["verdict"], row["cause"]), ("not measured", "deploy_private_unreachable"))
            self.assertNotIn("down", row["summary"].split(":")[0])
        heal_wiring.sweep(self.factory)
        self.assertEqual(self.open_incidents("deployment:intranet"), [])


class IncidentTest(Case):
    def test_FR_DPL2_AC_2_a_failure_opens_one_incident_counted_again_closed_on_recovery_and_never_twice(self):
        site = Site(self)
        site.status = 502
        self.follow(url=site.url("/"), private=True)
        first = self.run_check()
        self.assertEqual((first["verdict"], first["cause"]), ("failed", "deploy_down"))
        heal_wiring.sweep(self.factory)
        [opened] = self.open_incidents()
        cls = immune.classify(opened)
        self.assertEqual(cls["id"], "deployment_failing")
        self.assertIn("Open Destinations", [a["label"] for a in cls["remedies"]])
        [failing] = self.payloads("destination_failing")
        self.assertEqual(failing["destination"], "followed:web-prod")
        posts = agent_channel.messages(self.p, thread="deployments")
        self.assertTrue(any(m["id"] == failing["message"] for m in posts))
        # the destinations round and the destinations check leave the followed row to its own check
        cstore.enable(self.p, "destinations", person=PERSON, persona="developer")
        destinations_feedback.check(self.p, person=PERSON, persona="developer")
        dest = self.run_check(key="destinations")
        self.assertNotEqual(dest["verdict"], "failed")
        self.assertEqual(len(self.payloads("destination_failing")), 1)
        self.assertNotIn(site.url("/"), [u["url"] for u in infra_targets.urls(self.p)])
        second = self.run_check()
        self.assertEqual(second["verdict"], "failed")
        heal_wiring.sweep(self.factory)
        now = self.open_incidents()
        self.assertEqual([i["id"] for i in now], [opened["id"]])
        self.assertEqual(now[0]["count"], 2)
        failed_elsewhere = [i for i in inc.incidents(self.factory, pid=self.p.pid) if i["state"] not in inc.DONE
                            and i["where"] != f"check:{KEY}" and not str(i.get("message")).startswith("not measured")]
        self.assertEqual(failed_elsewhere, [])
        self.assertEqual(len(self.payloads("destination_failing")), 1)
        site.status = 200
        back = self.run_check()
        self.assertEqual(back["verdict"], "passed")
        self.assertEqual(back["incidents_closed"], [opened["id"]])
        self.assertEqual(self.open_incidents(), [])
        [recovered] = self.payloads("destination_recovered")
        self.assertEqual(recovered["destination"], "followed:web-prod")


class DriftTest(Case):
    def test_FR_DPL2_AC_5_behind_passes_unless_over_its_limit_and_an_unknown_commit_is_never_same(self):
        shas = with_history(self, self.p, 13)
        site = Site(self)
        site.version = json.dumps({"commit": shas[0]}).encode()
        self.versioned(site)
        row = self.run_check()
        self.assertEqual(row["verdict"], "passed")
        self.assertIn("12 commits behind main", row["summary"])
        self.versioned(site, max_behind=5)
        row = self.run_check()
        self.assertEqual((row["verdict"], row["cause"]), ("failed", "deploy_behind"))
        site.version = json.dumps({"commit": "f" * 40}).encode()
        self.versioned(site, max_behind=0)
        row = self.run_check()
        self.assertNotEqual(row["drift"]["state"], "same")
        self.assertIn(row["drift"]["state"], ("unknown", "not_measured"))
        self.assertTrue(row["drift"]["why"])
        self.assertTrue(deploy_drift.said(row["drift"]).startswith("drift not measured"))
        self.assertNotIn("same as", row["summary"])


class EventsTest(Case):
    def test_FR_DPL2_AC_6_the_baseline_and_a_new_deploy_are_seen_once_each_and_automations_offer_it(self):
        site = Site(self)
        self.versioned(site)
        self.run_check()
        self.run_check()
        site.version = json.dumps({"commit": "b" * 40}).encode()
        self.run_check()
        rows = deploy_events.seen(self.p, "web-prod")
        self.assertEqual([r["commit"] for r in rows], [SHA, "b" * 40])
        self.assertTrue(self.p.path("ops", "deployments_seen.jsonl").is_file())
        said = self.payloads("deployment_seen")
        self.assertEqual([s["first"] for s in said], [True, False])
        self.assertIn("deployment_seen", automations_events.COMMON_EVENTS)


class TraceTest(Case):
    def test_FR_DPL2_AC_7_the_trace_says_a_fix_runs_in_production_and_the_gap_lists_what_staging_has_more(self):
        shas = with_history(self, self.p, 4)
        prod, staging = Site(self), Site(self)
        prod.version = json.dumps({"commit": shas[1]}).encode()
        staging.version = json.dumps({"commit": shas[3]}).encode()
        self.versioned(prod)
        self.follow(name="web-staging", environment="staging", url=staging.url("/"), private=True,
                    readers=[{"kind": "version_url", "url": staging.url("/version.json")}])
        self.run_check()
        self.run_check(key="deployment:web-staging")
        out = govern_trace.trace(self.factory, self.p, shas[0])
        running = next(h for h in out["hops"] if h["key"] == "running")
        self.assertEqual(running["state"], "ok")
        self.assertIn("Running in production since", running["said"])
        gap = deploy_drift.gap(self.p, "web-staging", "web-prod")
        self.assertEqual(gap["state"], "measured")
        self.assertEqual({c["sha"] for c in gap["commits"]}, {shas[2][:7], shas[3][:7]})
        # a fix only in staging is "fixed, not live yet" in production
        late = govern_trace._running_hop(self.p, shas[3])
        self.assertIn(late["state"], ("ok", "look"))
        self.assertEqual(deploy_drift.contains(self.p, shas[3], shas[1]), False)


class ScoreTest(Case):
    def test_FR_DPL2_AC_8_the_column_says_failing_not_measured_and_suggested_and_the_fix_fits_the_unfollowed(self):
        github(self)
        down = Site(self)
        down.status = 502
        self.follow(url=down.url("/"), private=True)
        self.run_check()
        other = self.factory.new_project("Orders", mode="mixed", maturity="production")
        moved = Site(self)
        self.follow(other, readers=[{"kind": "version_url", "url": moved.url("/moved")}], private=True)
        row = self.run_check(other)
        self.assertEqual((row["verdict"], row["cause"]), ("not measured", "deploy_not_read"))
        third = self.factory.new_project("Booking", mode="mixed", maturity="production")
        flows = [{"file": ".github/workflows/deploy.yml", "environments": ["production"], "deploy_jobs": ["deploy"]}]
        with mock.patch.object(deploy_discover, "_workflows", return_value=flows):
            cells = {p.pid: deploy_score.cells(p)["deployments"] for p in (self.p, other, third)}
            found, problems = fixes.collect(self.factory)
        self.assertEqual(cells[self.p.pid].state, "failing")
        self.assertEqual(cells[other.pid].state, "not_measured")
        self.assertIn("redirects elsewhere", cells[other.pid].why)
        self.assertEqual(cells[third.pid].state, "suggested")
        self.assertEqual(cells[third.pid].fix, "deployments.follow.found")
        self.assertIn("deploy.yml", cells[third.pid].why)
        fix = next(f for f in found if f.id == "deployments.follow.found")
        self.assertEqual(fix.title, "Follow where it already runs")
        self.assertEqual(fix.projects, [third.pid])
        self.assertEqual(fix.args[third.pid]["environment"], "production")
        self.assertEqual(fix.args[third.pid]["readers"][0]["repo"], REPO)
        self.assertFalse([p for p in problems if p.startswith("deployments")])


class PrivacyTest(Case):
    def test_FR_DPL2_AC_2_no_address_host_repo_or_log_line_reaches_the_record_of_events(self):
        github(self)
        FakeGh(gh_answers()).use(self)
        site = Site(self)
        site.status = 502
        self.follow(url=site.url("/"), private=True,
                    readers=[{"kind": "gh_deployments", "environment": "production"},
                             {"kind": "version_url", "url": site.url("/version.json")}])
        self.run_check()
        site.status = 200
        self.run_check()
        boom = dataclasses.replace(deploy_readers.READERS["version_url"],
                                   read=lambda *a: (_ for _ in ()).throw(ValueError(f"cannot open {site.url('/')}")))
        with mock.patch.dict(deploy_readers.READERS, {"version_url": boom}):
            row = self.run_check()
        self.assertNotIn(site.url("/"), row["summary"])
        records = self.payloads("check_ran", "deployment_followed", "deployment_changed", "deployment_seen",
                                "destination_failing", "destination_recovered")
        self.assertGreaterEqual(len(records), 6)
        text = json.dumps(records)
        host = site.base.split("//", 1)[1]
        for secret in (site.url("/"), host, REPO, "version.json"):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
