"""kernel/intake_door.py: the one outside intake door at /i/ (C6), through a real cockpit server.

A test call and two test token kinds stand in for the areas' own (the relay's events, insights pushed). The criteria
named are those areas' (FR-DEV4-AC-4: a missing or wrong token, a wrong Content-Type and a body over 256 KB are
refused with their status and counted per address; FR-INS4-AC-5: the token travels in X-Rihmasto-Token, and an
Authorization header is ignored for a kind that does not take it).
"""

import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_cockpit import _DIRECT, CockpitTestCase  # noqa: E402

from kernel import intake_door as door  # noqa: E402
from kernel import scoped_tokens as st  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
RELAY = st.Kind(key="test_relay", prefix="tr_", label="relay test token", issuers=lambda f: ("developer", "it"),
                scope=lambda f, s: {"machine": "laptop"}, issued="t_issued", revoked="t_revoked", per_minute=100,
                bearer=True)
PUSH = st.Kind(key="test_push", prefix="tp_", label="push test token", issuers=lambda f: ("developer", "it"),
               scope=lambda f, s: {"feed": "notes"}, issued="t_issued", revoked="t_revoked", per_minute=100)


def _echo(factory, row, body, ctype):
    if body.startswith(b"bad"):
        raise ValueError("line 1: not a dev-event")
    if body.startswith(b"boom"):
        raise RuntimeError("an internal detail never shown")
    st.used(factory, row["id"], accepted=1)
    return 202, {"accepted": 1, "machine": row["scope"].get("machine"), "type": ctype}


class DoorTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        for kind in (RELAY, PUSH):
            st.register(kind)
            self.addCleanup(st.KINDS.pop, kind.key, None)
        door.register("/i/v1/test-events", door.Call(kind="test_relay", handler=_echo,
                                                     types=("application/json", "application/x-ndjson")))
        door.register("/i/v1/test-push", door.Call(kind="test_push", handler=_echo))
        for path in ("/i/v1/test-events", "/i/v1/test-push"):
            self.addCleanup(door.CALLS.pop, path, None)
        door.TRIES.by.clear()
        st.RATE.seen.clear()
        self.relay = st.issue(self.factory, "test_relay", {}, **DANA)["token"]
        self.push = st.issue(self.factory, "test_push", {}, **DANA)["token"]

    def post(self, path, body=b"[]", *, method="POST", ctype="application/json", headers=None):
        hdrs = {"Content-Type": ctype, **(headers or {})}
        req = urllib.request.Request(self.origin + path, data=body if method != "GET" else None, headers=hdrs,
                                     method=method)
        try:
            with _DIRECT.open(req, timeout=10) as res:
                return res.status, json.loads(res.read() or b"{}"), res.headers
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read() or b"{}"), exc.headers

    def test_FR_DEV4_AC_4_the_door_takes_a_post_with_its_token_and_refuses_the_rest_with_their_status(self):
        tok = {"X-Rihmasto-Token": self.relay}
        status, out, headers = self.post("/i/v1/test-events", headers=tok)
        self.assertEqual((status, out["accepted"], out["machine"]), (202, 1, "laptop"))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(self.post("/i/v1/test-events", b"{}\n", ctype="application/x-ndjson", headers=tok)[0], 202)
        self.assertEqual(self.post("/i/v1/test-events", method="GET", headers=tok)[0], 405)
        self.assertEqual(self.post("/i/v1/nothing", headers=tok)[0], 404)
        self.assertEqual(self.post("/i/v1/test-events", ctype="text/plain", headers=tok)[0], 415)
        self.assertEqual(self.post("/i/v1/test-events", b"x" * (door.MAX_BODY + 1), headers=tok)[0], 413)
        self.assertEqual(self.post("/i/v1/test-events", headers={**tok, "Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.post("/i/v1/test-events")[0], 401)
        self.assertEqual(self.post("/i/v1/test-events", headers={"X-Rihmasto-Token": "tr_" + "x" * 43})[0], 401)
        self.assertEqual(self.post("/i/v1/test-events", headers={"X-Rihmasto-Token": self.push})[0], 403)
        status, out, _ = self.post("/i/v1/test-events", b"bad line", headers=tok)
        self.assertEqual((status, out["error"]), (400, "line 1: not a dev-event"))
        status, out, _ = self.post("/i/v1/test-events", b"boom", headers=tok)
        self.assertEqual(status, 500)
        self.assertNotIn("internal detail", json.dumps(out))
        self.assertEqual(st.listed(self.factory, "test_relay")[0]["counts"], {"accepted": 2})

    def test_FR_DEV4_AC_4_refused_tries_are_counted_per_address_apart_from_the_reviewers_page(self):
        from kernel import hitl_page

        hitl_page._FAILS.clear()
        for _ in range(door.TRIES_PER_MINUTE):
            self.assertEqual(self.post("/i/v1/test-events", headers={"X-Rihmasto-Token": "tr_" + "y" * 43})[0], 401)
        self.assertEqual(self.post("/i/v1/test-events", headers={"X-Rihmasto-Token": self.relay})[0], 429)
        self.assertEqual(hitl_page._FAILS, {}, "the reviewer's page keeps its own count")
        door.TRIES.by.clear()
        self.assertEqual(self.post("/i/v1/test-events", headers={"X-Rihmasto-Token": self.relay})[0], 202)

    def test_FR_INS4_AC_5_the_token_travels_in_x_rihmasto_token_and_bearer_only_where_a_kind_takes_it(self):
        bearer = {"Authorization": "Bearer " + self.relay}
        self.assertEqual(self.post("/i/v1/test-events", headers=bearer)[0], 202, "the relay kind takes Bearer")
        self.assertEqual(self.post("/i/v1/test-push", headers={"Authorization": "Bearer " + self.push})[0], 401,
                         "the push kind ignores Authorization")
        both = {"X-Rihmasto-Token": self.push, "Authorization": "Bearer someone-elses-sign-in-token"}
        self.assertEqual(self.post("/i/v1/test-push", headers=both)[0], 202)
        self.assertEqual(self.post("/i/v1/test-events", headers={"X-Rihmasto-Token": "tr_" + "z" * 43,
                                                                 "Authorization": "Bearer " + self.relay})[0], 401,
                         "X-Rihmasto-Token is read first")

    def test_FR_DEV4_AC_4_a_path_is_registered_once_under_i_v1(self):
        call = door.Call(kind="test_relay", handler=_echo)
        for bad in ("/i/v1/test-events", "/in/insights", "/i/events", "/i/v1/x/"):
            with self.assertRaises(ValueError, msg=bad):
                door.register(bad, call)
        self.assertTrue(door.ours("/i/v1/anything") and door.ours("/i"))
        self.assertFalse(door.ours("/index.html") or door.ours("/api/i/x"))


if __name__ == "__main__":
    unittest.main()
