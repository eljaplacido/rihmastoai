"""The live acid test's harness, offline (FR-LIVE1-AC-1): tools/live_acid.py's plan and run sheet, its refusal of an
image without a digest, that every container publishes on 127.0.0.1 only, that no secret is in a file or a command,
and that the throwaway home's access file and keys are written there and nowhere else. Nothing here runs docker or
reaches a network."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import live_acid  # noqa: E402

DIGEST = "sha256:" + "ab" * 32
FILLED = {k: dict(v, digest=DIGEST) for k, v in live_acid.images().items()}
SUBJECTS = {"test-owner": "11111111-aaaa", "test-it": "22222222-bbbb", "test-dev": "33333333-cccc",
            "test-outsider": "44444444-dddd"}
ISSUER = "https://127.0.0.1:8443/realms/rihmasto-test"
JWKS = {"keys": [{"kty": "RSA", "kid": "k1", "n": "AQAB", "e": "AQAB"}]}


class ToolTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-acid-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_FR_LIVE1_AC_1_an_image_without_a_digest_is_refused_and_every_port_is_loopback(self) -> None:
        with self.assertRaises(live_acid.Refused) as caught:
            live_acid.commands("idp", live_acid.images())                 # the repository's digests are empty
        self.assertIn("no digest", str(caught.exception))
        for what in ("idp", "postgres"):
            cmds = live_acid.commands(what, FILLED)
            self.assertTrue(cmds)
            self.assertTrue(all(p.startswith("127.0.0.1:") for p in live_acid.ports(cmds)), live_acid.ports(cmds))
            self.assertTrue(live_acid.ports(cmds))
            for c in cmds:
                self.assertTrue(any(a.endswith("@" + DIGEST) for a in c), c)   # pulled by digest
        for c in live_acid.commands("idp", FILLED) + live_acid.commands("postgres", FILLED):
            for i, a in enumerate(c):
                if a == "-e":                                             # a secret is passed by name, never a value
                    name = c[i + 1]
                    self.assertTrue("=" not in name or name.split("=")[0] in ("KC_BOOTSTRAP_ADMIN_USERNAME",
                                                                               "POSTGRES_USER", "POSTGRES_DB"), name)

    def test_FR_LIVE1_AC_1_the_realm_and_the_commands_hold_no_secret(self) -> None:
        realm = json.loads((live_acid.LIVE / "keycloak-realm.json").read_text(encoding="utf-8"))
        text = json.dumps(realm).lower()
        for word in ("password", "secret\":", "credentials"):
            self.assertNotIn(word, text)
        self.assertEqual({g["name"] for g in realm["groups"]}, {"owners", "it", "developers"})
        self.assertEqual({u["username"] for u in realm["users"]}, set(live_acid.USERS))
        client = realm["clients"][0]
        self.assertEqual(client["clientId"], "rihmasto-cockpit")
        self.assertIn("groups", client["defaultClientScopes"])
        self.assertIn("oidc-audience-mapper", [m["protocolMapper"] for m in client["protocolMappers"]])
        for c in live_acid.realm_commands():
            joined = " ".join(c)
            self.assertNotRegex(joined, r"new-password [^\"$]")            # only "$NAME", expanded in the container

    def test_FR_LIVE1_AC_1_idp_setup_writes_only_the_throwaway_homes_access_folder(self) -> None:
        home = self.tmp / "home"
        (home / "projects").mkdir(parents=True)
        seen = []

        def opener(url: str) -> bytes:
            seen.append(url)
            return json.dumps(JWKS).encode("utf-8")

        folder = live_acid.idp_setup(home, ISSUER, "http://127.0.0.1:4180", SUBJECTS, pid="g1-demo", opener=opener)
        self.assertEqual(seen, [ISSUER + "/protocol/openid-connect/certs"])
        doc = json.loads((folder / "access.json").read_text(encoding="utf-8"))
        self.assertEqual((doc["mode"], doc["proxy"]["audience"]), ("enforced", "rihmasto-cockpit"))
        self.assertIn({"subject": f"{ISSUER}#33333333-cccc", "persona": "developer", "scope": ["g1-demo"]},
                      doc["bindings"])
        self.assertEqual(json.loads((folder / "jwks.json").read_text(encoding="utf-8")), JWKS)
        with self.assertRaises(live_acid.Refused):
            live_acid.idp_setup(home, "https://login.example.org/realms/x", "http://127.0.0.1:4180", SUBJECTS,
                                opener=opener)
        with self.assertRaises(live_acid.Refused):
            live_acid.write_access(home, doc, JWKS, live=home)            # never the live home
        with self.assertRaises(live_acid.Refused):
            live_acid.write_access(self.tmp / "not-a-home", doc, JWKS)

    def test_FR_LIVE1_AC_1_plan_says_what_is_missing_and_the_sheet_stays_outside_the_repository(self) -> None:
        rows = live_acid.plan({}, which=lambda name: name != "docker", table=live_acid.images())
        missing = {r["check"] for r in rows if not r["ok"]}
        self.assertIn("docker", missing)
        self.assertIn("image keycloak", missing)
        self.assertIn("env KC_BOOTSTRAP_ADMIN_PASSWORD", missing)
        path = live_acid.sheet(self.tmp / "sheets", table=FILLED, commit="abc123")
        text = path.read_text(encoding="utf-8")
        self.assertIn("abc123", text)
        self.assertIn(DIGEST, text)
        with self.assertRaises(live_acid.Refused):
            live_acid.sheet(live_acid.ROOT / "docs" / "live" / "sheet")
        self.assertEqual(live_acid.main(["sheet", "--out", str(live_acid.ROOT / "tmp-sheet")]), 2)
        self.assertFalse((live_acid.ROOT / "tmp-sheet").exists())


if __name__ == "__main__":
    unittest.main()
