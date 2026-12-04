"""kernel/scoped_tokens.py: one store for the scoped tokens tools elsewhere present (C5).

The relay's ``dr_`` and the insight push's ``xi_`` tokens are kinds of this store; their areas register them. Here
a test kind stands in. The criteria named are those areas' (FR-DEV4-AC-2: a token issued by the right persona,
shown once, kept as its sha256 only, expiring and revocable; FR-INS4-AC-5: the ledger names its id and expiry,
never the token).
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import scoped_tokens as st  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


def _scope(factory, asked):
    machine = str(asked.get("machine") or "")
    if not machine.isalnum():
        raise st.TokenRefused("name the machine the token reports for", 400)
    return {"machine": machine, "projects": ["*"], "address": "never-logged.example"}


KIND = st.Kind(key="test_relay", prefix="tt_", label="test token", issuers=lambda f: ("developer", "it"),
               scope=_scope, issued="test_token_issued", revoked="test_token_revoked", logged=("machine",),
               days=(1, 30, 90), live=2, per_minute=3, bearer=True)


class TokenCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        st.register(KIND)
        self.addCleanup(st.KINDS.pop, KIND.key, None)
        st.RATE.seen.clear()

    def ledger(self):
        return factory_project(self.factory).path("ledger.jsonl").read_text(encoding="utf-8").splitlines()


class IssueTest(TokenCase):
    def test_FR_DEV4_AC_2_a_token_is_shown_once_kept_as_its_sha256_and_the_ledger_names_its_id_only(self):
        got = st.issue(self.factory, "test_relay", {"machine": "laptop"}, days=7, **DANA)
        self.assertTrue(got["token"].startswith("tt_"))
        self.assertRegex(got["token"], st.TOKEN)
        self.assertEqual(got["expires"], "2026-11-29T12:00:00Z")
        stored = factory_project(self.factory).path(st.FILE).read_text(encoding="utf-8")
        self.assertNotIn(got["token"], stored)
        self.assertIn(st._sha(got["token"]), stored)
        listed = st.listed(self.factory, "test_relay")
        self.assertEqual([(r["id"], r["state"]) for r in listed], [(got["id"], "live")])
        self.assertNotIn("sha", listed[0])
        self.assertNotIn(got["token"], json.dumps(listed))
        entries = self.ledger()
        issued = [e for e in entries if got["id"] in e]
        self.assertEqual(len(issued), 1)
        self.assertIn('"machine":"laptop"', issued[0])
        for never in (got["token"], st._sha(got["token"]), "never-logged.example"):
            self.assertFalse(any(never in e for e in entries), never)

    def test_FR_DEV4_AC_2_only_the_kinds_issuers_make_or_revoke_a_token_within_its_days_and_live_limit(self):
        with self.assertRaises(st.TokenRefused) as caught:
            st.issue(self.factory, "test_relay", {"machine": "laptop"}, person="Dana Example",
                     persona="business_owner")
        self.assertEqual(caught.exception.status, 403)
        with self.assertRaises(st.TokenRefused):
            st.issue(self.factory, "test_relay", {"machine": "laptop"}, person="", persona="developer")
        for days in (0, 91, True, "7"):
            with self.assertRaises(st.TokenRefused, msg=repr(days)):
                st.issue(self.factory, "test_relay", {"machine": "laptop"}, days=days, **DANA)
        with self.assertRaises(st.TokenRefused):
            st.issue(self.factory, "test_relay", {"machine": "-oops"}, **DANA)
        with self.assertRaises(st.TokenRefused):
            st.issue(self.factory, "no_such_kind", {}, **DANA)
        st.issue(self.factory, "test_relay", {"machine": "laptop"}, **DANA)
        st.issue(self.factory, "test_relay", {"machine": "laptop"}, **DANA)
        with self.assertRaises(st.TokenRefused) as caught:
            st.issue(self.factory, "test_relay", {"machine": "laptop"}, **DANA)
        self.assertEqual(caught.exception.status, 409)
        st.issue(self.factory, "test_relay", {"machine": "desk"}, **DANA)

    def test_FR_DEV4_AC_2_a_kind_or_prefix_is_registered_once(self):
        with self.assertRaises(ValueError):
            st.register(KIND)
        with self.assertRaises(ValueError):
            st.register(st.Kind(key="other", prefix="tt_", label="x", issuers=lambda f: (), scope=_scope,
                                issued="a", revoked="b"))
        with self.assertRaises(ValueError):
            st.register(st.Kind(key="other", prefix="TT-", label="x", issuers=lambda f: (), scope=_scope,
                                issued="a", revoked="b"))


class RedeemTest(TokenCase):
    def test_FR_DEV4_AC_2_a_token_is_redeemed_in_constant_time_until_it_expires_or_is_revoked(self):
        got = st.issue(self.factory, "test_relay", {"machine": "laptop"}, days=1, **DANA)
        row = st.redeem(self.factory, got["token"])
        self.assertEqual((row["id"], row["scope"]["machine"], row["state"]), (got["id"], "laptop", "live"))
        self.assertNotIn("sha", row)
        for bad in ("tt_" + "x" * 43, "xx_" + "y" * 43, "", "tt_short", got["token"] + "z"):
            with self.assertRaises(st.TokenRefused, msg=bad) as caught:
                st.redeem(self.factory, bad)
            self.assertEqual(caught.exception.status, 401)
        with self.assertRaises(st.TokenRefused) as caught:
            st.redeem(self.factory, got["token"], kinds=("another",))
        self.assertEqual(caught.exception.status, 403)
        self.clock.advance(days=1, seconds=1)
        with self.assertRaises(st.TokenRefused) as caught:
            st.redeem(self.factory, got["token"])
        self.assertEqual(caught.exception.status, 403)
        self.assertIn("expired", str(caught.exception))
        self.assertEqual(st.listed(self.factory)[0]["state"], "expired")

    def test_FR_DEV4_AC_2_a_revoked_token_is_refused_at_once_and_the_rate_is_per_token(self):
        got = st.issue(self.factory, "test_relay", {"machine": "laptop"}, **DANA)
        for _ in range(KIND.per_minute):
            st.redeem(self.factory, got["token"])
        with self.assertRaises(st.TokenRefused) as caught:
            st.redeem(self.factory, got["token"])
        self.assertEqual(caught.exception.status, 429)
        self.clock.advance(seconds=61)
        st.redeem(self.factory, got["token"])
        out = st.revoke(self.factory, "test_relay", got["id"], person="Dana Example", persona="it", why="lost laptop")
        self.assertEqual(out["state"], "revoked")
        with self.assertRaises(st.TokenRefused) as caught:
            st.redeem(self.factory, got["token"])
        self.assertEqual(caught.exception.status, 403)
        with self.assertRaises(st.TokenRefused) as caught:
            st.revoke(self.factory, "test_relay", "TT-000000", **DANA)
        self.assertEqual(caught.exception.status, 404)
        self.assertTrue(any("test_token_revoked" in e and got["id"] in e for e in self.ledger()))

    def test_FR_DEV4_AC_2_use_is_counted_on_the_token_and_reading_creates_nothing(self):
        self.assertEqual(st.listed(self.factory), [])
        self.assertIsNone(factory_project(self.factory, create=False))
        got = st.issue(self.factory, "test_relay", {"machine": "laptop"}, **DANA)
        st.used(self.factory, got["id"], accepted=3, refused=1)
        st.used(self.factory, got["id"], accepted=2)
        st.used(self.factory, "TT-nothere", accepted=1)
        row = st.listed(self.factory)[0]
        self.assertEqual(row["counts"], {"accepted": 5, "refused": 1})
        self.assertEqual(row["last_used_at"], "2026-11-22T12:00:00Z")
        self.assertIs(st.kind_of(got["token"]), KIND)
        self.assertIsNone(st.kind_of("zz_" + "a" * 40))


if __name__ == "__main__":
    unittest.main()
