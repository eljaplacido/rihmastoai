"""The signed decision record verified on a pull request (M-013, FR-DEO1): with the key IT names, a DEO export is
signed and offers its standalone verifier; on a pull request the verifier checks the digest, the Ed25519 signature,
the project, that its commit is the head or an ancestor, every decision's quorum and the forbidden paths, and says
each failure. Without openssl the signature is not measured, never passed. Invented projects and repositories only.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import deo, deo_keys, deo_verify, governance_holds_chat, pack_sign, path_guard  # noqa: E402
from kernel.canon import Canon  # noqa: E402


def git(cwd, *args) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd,
                          check=True, capture_output=True, text=True, timeout=60).stdout.strip()


class Deo(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        if not pack_sign.openssl_path():
            self.skipTest("not measured: openssl is not installed here, so a signature cannot be made or checked")
        self.p = self.new(title="Loans")
        canon = Canon(self.p)
        cid = canon.card("change", "Show overdue loans first")["id"]
        canon.decide(cid, "accept", person="Pekka Example", persona="product_owner")
        self.key = self.tmp / "keys" / "deo.pem"
        deo_keys.keygen(self.key)
        env = mock.patch.dict(os.environ, {deo_keys.ENV: str(self.key)})
        env.start()
        self.addCleanup(env.stop)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        (self.repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "one")
        self.base = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        git(self.repo, "commit", "-q", "-am", "two")
        self.head = git(self.repo, "rev-parse", "HEAD")

    def commit_record(self, out: dict) -> Path:
        folder = self.repo / ".rihmasto"
        folder.mkdir(exist_ok=True)
        (folder / "deo.json").write_text(json.dumps({k: out[k] for k in ("deo", "digest", "signature")}),
                                         encoding="utf-8")
        (folder / "deo.pub").write_text(deo_keys.pub_file().read_text(encoding="utf-8"), encoding="utf-8")
        (folder / "verify_deo.py").write_text(out["verifier"], encoding="utf-8")
        return folder / "deo.json"

    def reasons(self, doc: dict) -> list[str]:
        path = self.repo / ".rihmasto" / "deo.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return deo_verify.verify(str(path), str(self.repo / ".rihmasto" / "deo.pub"), self.p.pid, self.base,
                                 self.head, cwd=str(self.repo))

    def test_FR_DEO1_AC_1_the_export_is_signed_with_the_key_it_names_and_offers_its_verifier(self):
        out = deo.export_deo(self.factory, self.p, commit=self.head)
        self.assertTrue(out["signature"]["signature_b64"])
        self.assertTrue(out["signing"]["signed"])
        self.assertEqual(out["signing"]["scope"], "platform")
        self.assertNotIn(str(self.key.read_text(encoding="utf-8"))[:40], json.dumps(out))   # never the key itself
        self.assertIn("def verify(", out["verifier"])
        self.assertIn("verify_deo.py --project " + self.p.pid, deo.github_workflow_yaml(self.p))
        self.assertEqual(out["pub"], deo_keys.pub_file().read_text(encoding="utf-8"))

    def test_FR_DEO1_AC_2_export_without_explicit_commit_resolves_local_git_head_and_verifies(self):
        self.p.update_meta(source_kind="adopted", upstream=str(self.repo))
        self.p.write("adopted.json", {"source": str(self.repo), "source_kind": "path"})
        out = deo.export_deo(self.factory, self.p)
        self.assertEqual(out["deo"]["commit"], self.head)
        self.assertEqual(out["pub"], deo_keys.pub_file().read_text(encoding="utf-8"))
        self.commit_record(out)
        self.assertEqual(self.reasons({k: out[k] for k in ("deo", "digest", "signature")}), [])

    def test_FR_DEO1_AC_2_the_committed_verifier_passes_a_good_record_on_its_own(self):
        self.commit_record(deo.export_deo(self.factory, self.p, commit=self.head))
        done = subprocess.run([sys.executable, "-I", ".rihmasto/verify_deo.py", "--project", self.p.pid, "--base",
                               self.base, "--head", self.head], cwd=self.repo, capture_output=True, text=True,
                              timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("DEO verified", done.stdout)

    def test_FR_DEO1_AC_3_a_tampered_digest_or_signature_fails_with_its_reason(self):
        out = deo.export_deo(self.factory, self.p, commit=self.head)
        self.commit_record(out)
        doc = {k: out[k] for k in ("deo", "digest", "signature")}
        changed = json.loads(json.dumps(doc))
        changed["deo"]["title"] = "Something else"
        self.assertTrue(any("digest does not match" in r for r in self.reasons(changed)))
        forged = json.loads(json.dumps(doc))
        forged["signature"]["signature_b64"] = base64.b64encode(b"\x01" * 64).decode("ascii")
        self.assertEqual(self.reasons(forged), ["the Ed25519 signature does not verify against the committed public key"])
        unsigned = dict(doc, signature=None)
        self.assertTrue(any("unsigned" in r for r in self.reasons(unsigned)))

    def test_FR_DEO1_AC_4_a_commit_not_in_the_head_and_another_project_fail(self):
        git(self.repo, "checkout", "-q", "-b", "side", self.base)
        (self.repo / "side.py").write_text("y = 1\n", encoding="utf-8")
        git(self.repo, "add", "side.py")
        git(self.repo, "commit", "-q", "-m", "side")
        side = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "checkout", "-q", "-")
        out = deo.export_deo(self.factory, self.p, commit=side)
        self.commit_record(out)
        got = self.reasons({k: out[k] for k in ("deo", "digest", "signature")})
        self.assertTrue(any("is not the head or an ancestor" in r for r in got), got)
        other = deo_verify.check_record({k: out[k] for k in ("deo", "digest", "signature")}, "another")
        self.assertTrue(any("not 'another'" in r for r in other), other)

    def test_FR_DEO1_AC_5_a_decision_short_of_its_quorum_and_a_forbidden_path_fail(self):
        path_guard.set_policy(self.p, forbidden_paths=["secrets/**"], person="Mia Example", persona="developer")
        (self.repo / "secrets").mkdir()
        (self.repo / "secrets" / "keys.txt").write_text("placeholder\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "three")
        self.head = git(self.repo, "rev-parse", "HEAD")
        out = deo.export_deo(self.factory, self.p, commit=self.head)
        self.commit_record(out)
        body = json.loads(json.dumps(out["deo"]))
        body["decisions"][0]["quorum_satisfied"] = False      # a record exported with a decision short of its quorum
        doc = {"deo": body, "digest": pack_sign.digest(body), "signature": pack_sign.sign(body, self.key)}
        got = self.reasons(doc)
        self.assertTrue(any("did not meet their quorum" in r for r in got), got)
        self.assertTrue(any("touches forbidden paths: secrets/keys.txt" in r for r in got), got)

    def test_FR_DEO1_AC_5_without_a_key_it_says_not_signed_and_how(self):
        with mock.patch.dict(os.environ, {deo_keys.ENV: ""}):
            st = deo_keys.state()
            self.assertFalse(st["signed"])
            self.assertIn(deo_keys.ENV, st["said"])
            self.assertIsNone(deo.export_deo(self.factory, self.p)["signature"])
            a = governance_holds_chat.answer(self.factory, "is the DEO signed", self.p, "it")
            self.assertIn("Not signed", a["answer"])
            self.assertIn("verify_deo.py", a["answer"])


if __name__ == "__main__":
    import unittest

    unittest.main()
