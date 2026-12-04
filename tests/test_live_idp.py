"""The identity test against a real provider, when asked (FR-LIVE1-AC-2; docs/acceptance.md, L7).

It runs only with ``RIHMA_LIVE_IDP=1`` and the issuer (``RIHMA_LIVE_ISSUER``), the sign-in proxy
(``RIHMA_LIVE_PROXY``) and the cockpit (``RIHMA_LIVE_COCKPIT``) all on loopback, after tools/live_acid.py has started
Keycloak and oauth2-proxy and written the throwaway home's access file; otherwise it is skipped, and the skip says why.
The test of the gate itself always runs.

Each test user's token comes from Keycloak's token endpoint (their password from ``RIHMA_LIVE_PASSWORD_<USER>``, the
client secret from ``OAUTH2_PROXY_CLIENT_SECRET``); the cockpit is called through oauth2-proxy and straight:

- each user is named, enforced ("enforced: signed in as");
- test-outsider is refused (403); test-dev deciding the deploy gate card ``RIHMA_LIVE_GATE`` (``<pid>/<card>``) is
  refused (403);
- a request straight to the cockpit with forged identity headers and no signed token is refused (401);
- the access file's change is in the throwaway home's factory ledger with its sha256 (``RIHMA_LIVE_HOME``).

    RIHMA_LIVE_IDP=1 RIHMA_LIVE_ISSUER=https://127.0.0.1:8443/realms/rihmasto-test RIHMA_LIVE_PROXY=http://127.0.0.1:4180 \\
        RIHMA_LIVE_COCKPIT=http://127.0.0.1:8787 python -m unittest tests.test_live_idp -v
"""

from __future__ import annotations

import json
import os
import ssl
import unittest
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

LOOPBACK = ("127.0.0.1", "localhost", "::1")
KEYS = ("RIHMA_LIVE_ISSUER", "RIHMA_LIVE_PROXY", "RIHMA_LIVE_COCKPIT")


def live_idp(environ: Mapping[str, str] | None = None) -> tuple[dict[str, str] | None, str]:
    """The addresses to check against, or None and why the live check does not run."""
    env = os.environ if environ is None else environ
    if env.get("RIHMA_LIVE_IDP") != "1":
        return None, "the live identity check runs with RIHMA_LIVE_IDP=1 (tools/live_acid.py starts the services)"
    cfg = {k: str(env.get(k) or "").strip() for k in KEYS}
    missing = [k for k, v in cfg.items() if not v]
    if missing:
        return None, f"{', '.join(missing)} not set"
    far = [k for k, v in cfg.items() if urllib.parse.urlsplit(v).hostname not in LOOPBACK]
    if far:
        return None, f"{', '.join(far)} is not loopback: the live check runs on this machine only"
    return cfg, ""


_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                      urllib.request.HTTPSHandler(context=ssl.create_default_context(
                                          cafile=os.environ.get("RIHMA_LIVE_CA") or None)))


def _call(url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None,
          method: str = "GET") -> tuple[int, Any]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with _DIRECT.open(req, timeout=20) as res:
            body = res.read()
            status = res.status
    except urllib.error.HTTPError as exc:
        with exc:
            body, status = exc.read(), exc.code
    try:
        return status, json.loads(body) if body else None
    except ValueError:
        return status, {"raw": body[:200].decode("utf-8", "replace")}


class GateTest(unittest.TestCase):
    def test_FR_LIVE1_AC_2_the_live_check_runs_only_when_asked_and_only_on_loopback(self) -> None:
        self.assertIsNone(live_idp({})[0])
        self.assertIn("RIHMA_LIVE_IDP=1", live_idp({})[1])
        local = {"RIHMA_LIVE_IDP": "1", "RIHMA_LIVE_ISSUER": "https://127.0.0.1:8443/realms/rihmasto-test",
                 "RIHMA_LIVE_PROXY": "http://127.0.0.1:4180", "RIHMA_LIVE_COCKPIT": "http://localhost:8787"}
        self.assertEqual(live_idp(local)[0]["RIHMA_LIVE_PROXY"], "http://127.0.0.1:4180")
        far = dict(local, RIHMA_LIVE_ISSUER="https://login.example.org/realms/rihmasto-test")
        self.assertIsNone(live_idp(far)[0])
        self.assertIn("not loopback", live_idp(far)[1])
        self.assertIn("RIHMA_LIVE_COCKPIT", live_idp(dict(local, RIHMA_LIVE_COCKPIT=""))[1])


CFG, WHY = live_idp()


@unittest.skipIf(CFG is None, WHY)
class LiveIdentityTest(unittest.TestCase):
    def token(self, user: str) -> str:
        var = "RIHMA_LIVE_PASSWORD_" + user.upper().replace("-", "_")
        if not os.environ.get(var) or not os.environ.get("OAUTH2_PROXY_CLIENT_SECRET"):
            self.skipTest(f"{var} and OAUTH2_PROXY_CLIENT_SECRET name the test user's password and the client secret")
        form = urllib.parse.urlencode({"grant_type": "password", "client_id": "rihmasto-cockpit",
                                       "client_secret": os.environ["OAUTH2_PROXY_CLIENT_SECRET"], "username": user,
                                       "password": os.environ[var], "scope": "openid email profile groups"}).encode()
        status, out = _call(f"{CFG['RIHMA_LIVE_ISSUER']}/protocol/openid-connect/token", data=form, method="POST",
                            headers={"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 200, out)
        return out["access_token"]

    def proxied(self, user: str, path: str, **kw: Any) -> tuple[int, Any]:
        return _call(CFG["RIHMA_LIVE_PROXY"] + path, headers={"Authorization": f"Bearer {self.token(user)}"}, **kw)

    def test_FR_LIVE1_AC_2_each_user_is_named_enforced_through_the_proxy(self) -> None:
        for user in ("test-owner", "test-it", "test-dev"):
            status, meta = self.proxied(user, "/api/meta")
            self.assertEqual(status, 200, meta)
            self.assertTrue(meta["access"]["note"].startswith("enforced: signed in as"), meta["access"])

    def test_FR_LIVE1_AC_2_the_outsider_and_a_developer_deciding_the_deploy_gate_are_refused(self) -> None:
        status, _ = self.proxied("test-outsider", "/api/meta")
        self.assertEqual(status, 403)
        gate = os.environ.get("RIHMA_LIVE_GATE", "")
        if "/" not in gate:
            self.skipTest("RIHMA_LIVE_GATE names the deploy gate card as <pid>/<card>")
        pid, card = gate.split("/", 1)
        body = json.dumps({"verdict": "approve", "reason": "live acid", "persona": "developer"}).encode()
        status, out = self.proxied("test-dev", f"/api/projects/{pid}/cards/{card}/decide", data=body, method="POST")
        self.assertEqual(status, 403, out)

    def test_FR_LIVE1_AC_2_forged_identity_headers_without_a_token_are_refused(self) -> None:
        status, _ = _call(CFG["RIHMA_LIVE_COCKPIT"] + "/api/meta",
                          headers={"X-Forwarded-User": "test-owner", "X-Forwarded-Email": "test-owner@example.invalid",
                                   "X-Forwarded-Groups": "owners"})
        self.assertEqual(status, 401)

    def test_FR_LIVE1_AC_2_the_access_files_change_is_recorded_with_its_sha256(self) -> None:
        home = os.environ.get("RIHMA_LIVE_HOME")
        if not home:
            self.skipTest("RIHMA_LIVE_HOME names the throwaway home tools/live_acid.py idp-setup wrote")
        from kernel.access import CHANGED
        from kernel.store import Factory

        records = Factory(Path(home)).project("_factory").ledger().of_kind(CHANGED)
        self.assertTrue(records)
        self.assertRegex(records[-1]["event"]["payload"]["sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
