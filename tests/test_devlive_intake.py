"""FR-DEV4-AC-2..5 and FR-DEV4-AC-8: the relay token, the intake door's two calls (/i/v1/events, /i/v1/logs) through
a real cockpit server, OpenTelemetry logs read as dev-event/1, and a harness with no reader here shown as lanes.
Every machine, project and token is made up; nothing connects anywhere but the test server on this computer."""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from devlive_fakes import REMOTE_CWD, event, lines, machine  # noqa: E402
from test_cockpit import _DIRECT, CockpitTestCase  # noqa: E402

from kernel import (  # noqa: E402
    devlive,
    devlive_attr,
    devlive_contract,
    devlive_reading,
    devlive_store,
    devlive_tokens,
    devprobe,
    intake_door,
    project_origin,
    scoped_tokens,
)
from kernel.learn import factory_project  # noqa: E402


def stamp(seconds_ago: float = 30) -> str:
    return dt.datetime.fromtimestamp(time.time() - seconds_ago, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def otlp(project: str | None = "shop") -> dict:
    nano = str(int((time.time() - 20) * 1e9))
    attr = lambda k, v: {"key": k, "value": {"boolValue": v} if isinstance(v, bool) else {"stringValue": v}}  # noqa: E731
    res = [attr("service.name", "claude-code"), attr("session.id", "otel-sess-1")]
    if project:
        res.append(attr("rihmasto.project", project))
    recs = [{"timeUnixNano": nano, "body": {"stringValue": "claude_code.user_prompt"},
             "attributes": [attr("event.name", "claude_code.user_prompt"), attr("prompt", "add the cart page " + "x" * 300)]},
            {"timeUnixNano": nano, "attributes": [attr("event.name", "claude_code.tool_result"), attr("tool_name", "Bash"),
                                                  attr("success", "true")]},
            {"timeUnixNano": nano, "attributes": [attr("event.name", "claude_code.tool_result"), attr("tool_name", "Edit"),
                                                  attr("success", "false")]},
            {"timeUnixNano": nano, "attributes": [attr("event.name", "claude_code.api_error"), attr("session.id", "own-1")]},
            {"timeUnixNano": nano, "attributes": [attr("event.name", "vendor.something_new")]}]
    return {"resourceLogs": [{"resource": {"attributes": res}, "scopeLogs": [{"logRecords": recs}]}]}


class IntakeTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        intake_door.TRIES.by.clear()
        scoped_tokens.RATE.seen.clear()
        devlive.clear_cache()
        self.shop = self.factory.new_project("Shop", mode="mixed", maturity="demo")
        self.other = self.factory.new_project("Orders", mode="mixed", maturity="demo")
        machine(self.factory, "cloud-box", reach="https")

    def relay(self, projects=None, **kw) -> dict:
        return devlive_tokens.issue(self.factory, machine="cloud-box", projects=projects or [self.shop.pid],
                                    person="Aino", persona="it", **kw)

    def post(self, path, body, *, ctype="application/json", headers=None):
        req = urllib.request.Request(self.origin + path, data=body, headers={"Content-Type": ctype, **(headers or {})},
                                     method="POST")
        try:
            with _DIRECT.open(req, timeout=10) as res:
                return res.status, json.loads(res.read() or b"{}")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read() or b"{}")

    def ledgers(self) -> int:
        return sum(len(p.ledger().records()) for p in self.factory.projects())

    def test_FR_DEV4_AC_2_a_relay_token_is_shown_once_kept_as_a_hash_and_issued_by_whom_may(self):
        got = self.relay(days=None, front="https://rihmasto.example.com")
        self.assertTrue(got["token"].startswith("dr_"))
        self.assertGreaterEqual(len(got["token"]), 3 + 43)                                 # 256 random bits
        self.assertEqual(got["expires"][:10], (self.factory.clock.now() + dt.timedelta(days=30)).strftime("%Y-%m-%d"))
        self.assertEqual(got["endpoint"], "https://rihmasto.example.com/i/v1/events")
        self.assertIn("X-Rihmasto-Token", got["how"]["curl"])
        kept = json.dumps([p.read_text(encoding="utf-8") for p in self.factory.home.rglob("*.json")])
        self.assertNotIn(got["token"], kept)                                               # only its hash is kept
        logged = factory_project(self.factory).ledger().of_kind(devlive_tokens.ISSUED)[-1]["event"]["payload"]
        self.assertEqual((logged["token"], logged["machine"], logged["projects"], logged["days"]),
                         (got["id"], "cloud-box", [self.shop.pid], 30))
        self.assertNotIn(got["token"], json.dumps(factory_project(self.factory).ledger().records()))
        listed = devlive_tokens.listed(self.factory)[0]
        self.assertEqual((listed["id"], listed["state"], listed["received"]), (got["id"], "live", 0))
        self.assertNotIn(got["token"], json.dumps(listed))
        for days in (0, 91):
            with self.assertRaises(scoped_tokens.TokenRefused):
                self.relay(days=days)
        with self.assertRaises(scoped_tokens.TokenRefused) as refused:
            devlive_tokens.issue(self.factory, machine="cloud-box", projects=["*"], person="Aino", persona="operations")
        self.assertIn("developer, it", str(refused.exception))
        with mock.patch("kernel.teams.is_solo", return_value=False):                       # a team: IT's alone
            with self.assertRaises(scoped_tokens.TokenRefused):
                devlive_tokens.issue(self.factory, machine="cloud-box", projects=["*"], person="Aino", persona="developer")
            self.assertTrue(devlive_tokens.issue(self.factory, machine="cloud-box", projects=[self.other.pid],
                                                 person="Ilkka", persona="it")["token"])
        devlive_tokens.revoke(self.factory, got["id"], person="Aino", persona="it")
        status, _ = self.post("/i/v1/events", lines([event(stamp())]), ctype="application/x-ndjson",
                              headers={"X-Rihmasto-Token": got["token"]})
        self.assertIn(status, (401, 403))                                                  # a revoked token
        expired = self.relay(days=1)
        self.clock.advance(days=2)
        status, _ = self.post("/i/v1/events", lines([event(stamp())]), ctype="application/x-ndjson",
                              headers={"X-Rihmasto-Token": expired["token"]})
        self.assertIn(status, (401, 403))                                                  # an expired token

    def test_FR_DEV4_AC_3_events_are_kept_for_the_tokens_machine_and_person_whatever_they_claim(self):
        tok = {"X-Rihmasto-Token": self.relay()["token"]}
        before = self.ledgers()
        at = stamp()                                       # one time: the repeat below is the same event
        claim = dict(event(at, session="s-1"), machine="somewhere-else", person="Mallory")
        body = json.dumps([claim, event(stamp(20), "prompt.submitted", session="s-1", summary="add the cart"),
                           event(stamp(), session="s-9", project=self.other.pid, cwd=None),
                           event(stamp(), "file.deleted")]).encode()
        status, out = self.post("/i/v1/events", body, headers=tok)
        self.assertEqual(status, 200, out)
        self.assertEqual((out["accepted"], out["duplicates"], out["machine"]), (2, 0, "cloud-box"))
        whys = {r["line"]: r["why"] for r in out["refused"]}
        self.assertIn("reports for " + self.shop.pid + " only", whys[3])                  # outside its scope
        self.assertIn("is not one of", whys[4])                                            # broken: its reason
        again = lines([event(at, session="s-1"), event(stamp(5), "tool.completed", session="s-1", unknown=1)])
        status, out = self.post("/i/v1/events", again, ctype="application/x-ndjson", headers=tok)
        self.assertEqual((status, out["accepted"], out["duplicates"]), (200, 1, 1))
        self.assertEqual(out["dropped_fields"], 1)                                      # the unknown field
        kept = devlive_store.read(self.factory, "cloud-box")
        self.assertEqual({(r["machine"], r["person"], r["source"]) for r in kept}, {("cloud-box", "Aino", "relay")})
        row = devlive_tokens.listed(self.factory)[0]
        self.assertEqual((row["received"], row["claimed_other"]), (3, 1))                 # the claim is counted
        self.assertEqual(self.ledgers(), before)                                          # no ledger record

    def test_FR_DEV4_AC_1_a_relay_token_in_what_an_agent_ran_is_never_kept_or_shown(self):
        got = self.relay(front="https://rihmasto.example.com")
        leak = re.compile(r"dr_[A-Za-z0-9_-]{20,}")
        for text in got["how"].values():                         # the cockpit's own copy-paste lines, as run
            self.assertIsNone(leak.search(devprobe.clean(text, 60) or ""), text)
            self.assertIsNone(leak.search(devprobe.clean(text, 400) or ""), text)
        relay, curl = got["how"]["relay"], got["how"]["curl"]
        body = lines([event(stamp(9), session="s-t"),
                      event(stamp(8), "tool.completed", session="s-t", tool="Bash", target=relay),
                      event(stamp(7), "prompt.submitted", session="s-t", summary="please run " + relay),
                      event(stamp(6), "test.ran", session="s-t", tool="Bash", target=curl,
                            test={"command": relay, "outcome": "passed"}),
                      event(stamp(5), "tool.completed", session="s-t", tool="Bash", target=curl)])
        status, out = self.post("/i/v1/events", body, ctype="application/x-ndjson",
                                headers={"X-Rihmasto-Token": got["token"]})
        self.assertEqual((status, out["accepted"]), (200, 5), out)
        kept = json.dumps(devlive_store.read(self.factory, "cloud-box"))
        self.assertIn("[redacted]", kept)
        self.assertIsNone(leak.search(kept), kept)
        self.assertNotIn(got["token"][3:23], kept)
        devlive.clear_cache()
        for path in ("/api/devlive", f"/api/projects/{self.shop.pid}/devlive"):   # what every persona reads back
            status, view, _ = self.call("GET", path)
            self.assertEqual(status, 200, view)
            self.assertIsNone(leak.search(json.dumps(view)), path)
        self.assertIn("s-t", json.dumps(devlive.folded(self.factory, "cloud-box")["sessions"]))

    def test_FR_DEV4_AC_3_a_token_for_two_projects_cannot_put_a_session_in_a_third_by_its_origin(self):
        payroll = self.factory.new_project("Payroll", mode="mixed", maturity="demo")
        payroll.write("adopted.json", {"source": "https://git.example.com/acme/payroll.git", "source_kind": "url",
                                       "origin": "https://git.example.com/acme/payroll.git"})
        project_origin.clear_cache()
        self.assertEqual(devlive_attr.origins(self.factory).get("git.example.com/acme/payroll"), payroll.pid)
        both = [self.shop.pid, self.other.pid]
        cwd = "/srv/elsewhere/payroll-copy"
        state = event(stamp(), "git.state", session=None, harness="git", cwd=cwd,
                      git={"branch": "main", "remote": "git@git.example.com:acme/payroll.git"})
        status, out = self.post("/i/v1/events", lines([event(stamp(), session="s-p", cwd=cwd), state]),
                                ctype="application/x-ndjson", headers={"X-Rihmasto-Token": self.relay(both)["token"]})
        self.assertEqual((status, out["accepted"]), (200, 1), out)
        self.assertEqual([r["line"] for r in out["refused"]], [2])                       # payroll's, by its origin
        self.assertIn("reports for " + ", ".join(sorted(both)) + " only", out["refused"][0]["why"])
        # however a git state got in, a two-project token's session is never a third project's when read
        rec = devlive_contract.normalise(state, machine="cloud-box", person="Aino", source="relay", now=time.time())
        rec.pop("dropped", None)
        devlive_store.add(self.factory, "cloud-box", [rec | {"scope": both}], now=time.time())
        devlive.clear_cache()
        row = {r["id"]: r for r in devlive.attributed(self.factory, "cloud-box", here=False, now=time.time())}["s-p"]
        self.assertIsNone(row["pid"])
        self.assertEqual(row["why"], "outside its token's projects")
        # an all-projects token's session in the same folder is payroll's, by its repository's origin
        wide = devlive_contract.normalise(event(stamp(), session="s-w", cwd=cwd), machine="cloud-box", person="Aino",
                                          source="relay", now=time.time())
        wide.pop("dropped", None)
        devlive_store.add(self.factory, "cloud-box", [wide | {"scope": ["*"]}], now=time.time())
        devlive.clear_cache()
        row = {r["id"]: r for r in devlive.attributed(self.factory, "cloud-box", here=False, now=time.time())}["s-w"]
        self.assertEqual((row["pid"], row["match"]), (payroll.pid, "origin"))

    def test_FR_DEV4_AC_4_a_bad_post_is_refused_with_its_status_and_nothing_is_kept(self):
        tok = {"X-Rihmasto-Token": self.relay()["token"]}
        one = lines([event(stamp())])
        cases = [({}, one, "application/x-ndjson", 401), ({"X-Rihmasto-Token": "dr_wrong"}, one, "application/x-ndjson", 401),
                 (tok, one, "text/plain", 415), (tok, b"[" + b" " * (300 * 1024) + b"]", "application/json", 413),
                 (tok, json.dumps([event(stamp(), session=f"s{i}") for i in range(501)]).encode(), "application/json", 413),
                 (dict(tok, Origin="https://elsewhere.example.com"), one, "application/x-ndjson", 403)]
        for headers, body, ctype, want in cases:
            status, _ = self.post("/i/v1/events", body, ctype=ctype, headers=headers)
            self.assertEqual(status, want, (headers, ctype, len(body)))
        self.assertEqual(devlive_store.read(self.factory, "cloud-box"), [])
        intake_door.TRIES.by.clear()
        codes = [self.post("/i/v1/events", one, ctype="application/x-ndjson", headers={"X-Rihmasto-Token": "dr_x"})[0]
                 for _ in range(intake_door.TRIES_PER_MINUTE + 2)]
        self.assertEqual(codes[-1], 429)                                                  # more refused tries
        intake_door.TRIES.by.clear()
        slow = dataclasses.replace(scoped_tokens.KINDS[devlive_tokens.KIND], per_minute=2)
        with mock.patch.dict(scoped_tokens.KINDS, {devlive_tokens.KIND: slow}):
            codes = [self.post("/i/v1/events", lines([event(stamp(), session=f"r{i}")]), ctype="application/x-ndjson",
                               headers=tok)[0] for i in range(4)]
        self.assertEqual(codes[-1], 429)                                                  # past its posts per minute

    def test_FR_DEV4_AC_5_opentelemetry_logs_become_events_of_the_agents_session(self):
        tok = self.relay()["token"]
        status, out = self.post("/i/v1/logs", json.dumps(otlp(self.shop.pid)).encode(),
                                headers={"Authorization": "Bearer " + tok})
        self.assertEqual(status, 200, out)
        self.assertEqual(out, {"partialSuccess": {}})
        kept = devlive_store.read(self.factory, "cloud-box")
        self.assertEqual(sorted(r["event"] for r in kept),
                         ["other", "other", "prompt.submitted", "tool.completed", "tool.failed"])
        self.assertEqual({r["session"] for r in kept}, {"otel-sess-1", "own-1"})          # the record's own first
        self.assertEqual({r["source"] for r in kept}, {"otlp"})
        prompt = next(r for r in kept if r["event"] == "prompt.submitted")
        self.assertLessEqual(len(prompt["summary"]), 143)
        self.assertEqual(next(r for r in kept if r["name"] == "vendor.something_new")["summary"], None)
        devlive.clear_cache()
        rows = devlive.attributed(self.factory, "cloud-box", here=False, now=time.time())
        self.assertEqual({r["pid"] for r in rows}, {self.shop.pid})                       # by the token's one project
        status, out = self.post("/i/v1/logs", b"\x0a\x0b protobuf", ctype="application/x-protobuf",
                                headers={"X-Rihmasto-Token": tok})
        self.assertEqual(status, 415)
        wide = devlive_tokens.issue(self.factory, machine="cloud-box", projects=["*"], person="Aino", persona="it")
        bad = otlp("no-such-project")
        bad["resourceLogs"][0]["scopeLogs"][0]["logRecords"].append({"timeUnixNano": "1", "attributes": []})
        status, out = self.post("/i/v1/logs", json.dumps(bad).encode(), headers={"X-Rihmasto-Token": wide["token"]})
        self.assertEqual(status, 200)
        self.assertEqual(out["partialSuccess"]["rejectedLogRecords"], 1)                  # the record a week old

    def test_FR_DEV4_AC_8_a_harness_with_no_reader_here_reports_and_its_sessions_are_lanes(self):
        from kernel import agent_sessions

        here = devlive.this_name(self.factory)
        machine(self.factory, here, reach="hand")
        tok = devlive_tokens.issue(self.factory, machine=here, projects=[self.shop.pid], person="Aino", persona="it")
        self.post("/i/v1/events", lines([event(stamp(), session="oc-1", harness="opencode", cwd=REMOTE_CWD),
                                         event(stamp(), session="cc-1", harness="claude-code")]),
                  ctype="application/x-ndjson", headers={"X-Rihmasto-Token": tok["token"]})
        devlive.clear_cache()
        with mock.patch.dict(agent_sessions.NO_READER, {"opencode": "OpenCode: cannot read its sessions yet"}), \
                mock.patch.object(agent_sessions, "_installed", return_value={"opencode": True}, create=True):
            view = agent_sessions.project_view(self.shop)
        lanes = [s for s in view["sessions"] if s.get("machine")]
        self.assertEqual([(s["harness"], s["machine"]) for s in lanes], [("opencode", here)])   # claude-code: read live
        self.assertFalse([c for c in view.get("cannot_see", []) if "OpenCode" in c])
        intake = __import__("kernel.devlive_across", fromlist=["intake"]).intake(None)
        self.assertTrue(intake["local_only"])
        self.assertIn("/i/v1/logs", intake["logs"])
        self.assertEqual(devlive_reading.folders_of(self.shop), [])                       # nothing written anywhere

    def test_FR_DEV4_AC_5_gnomon_otlp_resource_spans_become_events(self):
        tok = self.relay()["token"]
        now_ns = str(int(time.time() * 1e9))
        payload = {
            "resourceSpans": [{
                "resource": {"attributes": [
                    {"key": "service.name", "value": {"stringValue": "gnomon"}},
                    {"key": "rihmasto.project", "value": {"stringValue": self.shop.pid}},
                ]},
                "scopeSpans": [{"scope": {"name": "gnomon.audit_export"}, "spans": [
                    {
                        "traceId": "1234567890abcdef1234567890abcdef",
                        "spanId": "1234567890abcdef",
                        "name": "gnomon.run",
                        "startTimeUnixNano": now_ns,
                        "endTimeUnixNano": now_ns,
                        "attributes": [
                            {"key": "gnomon.session_sha256", "value": {"stringValue": "ab" * 32}},
                        ],
                        "events": [
                            {"name": "gnomon.tool_call", "timeUnixNano": now_ns, "attributes": []},
                            {"name": "gnomon.guard_decision", "timeUnixNano": now_ns, "attributes": []},
                            "not-an-object",
                        ],
                    },
                    {
                        "traceId": "1234567890abcdef1234567890abcdef",
                        "spanId": "fedcba0987654321",
                        "name": "gnomon.model_call",
                        "startTimeUnixNano": now_ns,
                        "endTimeUnixNano": now_ns,
                        "attributes": [],
                    },
                    "bad-span",
                ]}],
            }]
        }
        status, out = self.post("/i/v1/logs", json.dumps(payload).encode(),
                                headers={"Authorization": "Bearer " + tok})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["partialSuccess"]["rejectedLogRecords"], 2)
        kept = devlive_store.read(self.factory, "cloud-box")
        self.assertEqual({r["harness"] for r in kept}, {"gnomon"})
        self.assertEqual(sorted(r["event"] for r in kept),
                         ["other", "other", "session.started", "tool.completed"])
        sessions = {r["session"] for r in kept}
        self.assertIn("ab" * 32, sessions)
        self.assertEqual(len(sessions), 2)
