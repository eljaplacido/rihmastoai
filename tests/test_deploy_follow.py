"""Following a deployment (FR-DPL1 AC-1..3): what is kept, what is refused, and who may.

A person follows a place the project already runs: its address and how to read which version runs there. What is
kept stays in the project's ``deployments.json``; the ledger names the deployment, its environment, tier and the
readers' kinds, never the address or the repository. Credentials, query strings, option-looking values and private
addresses not marked private are refused before anything is written. No network, gh or ssh runs here.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_fakes import PERSON, REPO, github, ssh_machine  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import deploy_follow  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.deploy_readers import DeploymentRefused  # noqa: E402

URL = "https://www.example.org/"


class Case(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.factory.new_project("Webshop", mode="mixed", maturity="production")
        github(self)

    def follow(self, persona="developer", **fields):
        row = {"name": "web-prod", "environment": "production", "url": URL,
               "readers": [{"kind": "gh_deployments", "environment": "production"}]} | fields
        return deploy_follow.follow(self.p, row, person=PERSON, persona=persona)

    def records(self, *kinds):
        return [r["event"]["payload"] for k in kinds for r in self.p.ledger().of_kind(k)]


class FollowTest(Case):
    def test_FR_DPL1_AC_1_following_keeps_it_with_the_origins_repo_and_enables_its_check_every_15m(self):
        out = self.follow()
        self.assertTrue(out["followed"])
        self.assertEqual(out["check"], "deployment:web-prod")
        kept = json.loads(self.p.path("deployments.json").read_text(encoding="utf-8"))["followed"]
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["readers"], [{"kind": "gh_deployments", "environment": "production", "repo": REPO}])
        self.assertEqual(kept[0]["url"], URL)
        self.assertEqual(kept[0]["every"], "15m")
        enabled = cstore.enabled(self.p)["deployment:web-prod"]
        self.assertEqual(enabled["every"], "15m")
        self.assertEqual(enabled["config"], {"deployment": "web-prod"})
        enabling = self.records("check_enabled")[-1]
        self.assertEqual(enabling["person"], PERSON)
        [said] = self.records("deployment_followed")
        self.assertEqual(said["deployment"], "web-prod")
        self.assertEqual(said["environment"], "production")
        self.assertEqual(said["tier"], "prod")
        self.assertEqual(said["readers"], ["gh_deployments"])
        text = json.dumps(said)
        self.assertNotIn("example.org", text)
        self.assertNotIn(REPO, text)
        # a change names what changed, and never the address either
        self.follow(url="https://shop.example.org/")
        [changed] = self.records("deployment_changed")
        self.assertEqual(changed["changed"], ["url"])
        self.assertNotIn("example.org", json.dumps(changed))
        # stopping switches the check off and keeps the record
        deploy_follow.unfollow(self.p, "web-prod", person=PERSON, persona="developer")
        self.assertNotIn("deployment:web-prod", cstore.enabled(self.p))
        self.assertEqual(self.records("deployment_unfollowed")[-1]["deployment"], "web-prod")
        self.assertEqual(deploy_follow.listed(self.p), [])

    def test_FR_DPL1_AC_1_a_name_outside_the_check_keys_rule_is_refused(self):
        for name in ("Web Prod", "-web", "a" * 40, "web/prod"):
            with self.assertRaises(DeploymentRefused):
                self.follow(name=name)


class RefusedTest(Case):
    def test_FR_DPL1_AC_2_credentials_queries_options_and_private_addresses_are_refused_and_nothing_is_written(self):
        cases = {
            "user and password": ({"url": "https://admin:hunter2@www.example.org/"}, "no user or password"),
            "query string": ({"url": "https://www.example.org/?key=abc"}, "query string"),
            "token setting": ({"readers": [{"kind": "gh_deployments", "environment": "production",
                                            "token": "x"}]}, "keeps no credentials"),
            "token field": ({"api_token": "x"}, "keeps no credentials"),
            "unknown kind": ({"readers": [{"kind": "ftp"}]}, "a reader is one of"),
            "option-looking workflow": ({"readers": [{"kind": "gh_actions", "workflow": "-deploy.yml"}]},
                                        "a workflow file"),
            "private address": ({"url": "http://10.0.0.5/"}, "mark the deployment private"),
            "localhost": ({"url": "http://localhost:8080/"}, "mark the deployment private"),
        }
        for what, (fields, words) in cases.items():
            with self.subTest(what):
                with self.assertRaises(DeploymentRefused) as caught:
                    self.follow(**fields)
                self.assertIn(words, str(caught.exception))
        self.assertFalse(self.p.path("deployments.json").exists())
        self.assertEqual(cstore.enabled(self.p), {})
        self.assertEqual(self.records("deployment_followed"), [])
        # the same private address is followed once it is marked private
        self.assertTrue(self.follow(url="http://10.0.0.5/", private=True)["followed"])


class WhoMayTest(Case):
    def test_FR_DPL1_AC_3_a_business_owner_and_a_product_owners_ssh_reader_are_refused_a_developers_is_kept(self):
        ssh_machine(self.factory)
        with self.assertRaises(DecisionRefused) as caught:
            self.follow(persona="business_owner")
        self.assertIn("developer", str(caught.exception))
        ssh = [{"kind": "ssh", "machine": "build-server", "template": "docker", "container": "web"}]
        with self.assertRaises(DeploymentRefused) as caught:
            self.follow(persona="product_owner", readers=ssh)
        self.assertIn("developer or it", str(caught.exception))
        self.assertEqual(deploy_follow.listed(self.p), [])
        out = self.follow(persona="developer", readers=ssh)
        self.assertEqual(out["deployment"]["readers"],
                         [{"kind": "ssh", "machine": "build-server", "template": "docker", "container": "web"}])
        [said] = self.records("deployment_followed")
        self.assertEqual(said["machine"], "build-server")
        self.assertNotIn("build-server.example.org", json.dumps(said))
        # a machine not registered, or not reached over ssh, is refused with what to do
        with self.assertRaises(DeploymentRefused) as caught:
            self.follow(name="other", readers=[{"kind": "ssh", "machine": "gpu-box", "template": "docker",
                                                "container": "web"}])
        self.assertIn("register it", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
