"""Unit tests for the Amazon ECS (`aws-ecs`) paved road (`kernel/roads_aws.py`, FR-AWS1)."""

import tempfile
import unittest
from pathlib import Path

from kernel import roads
from kernel.evidence_pack import FACTORY_RUN, UNVERIFIED, governance_map
from kernel.roads import PavedRoads, rmtree, validate_package
from kernel.roads_aws import AwsCLI, AwsEcsRoad, config_problems, validate_ecs
from kernel.store import Factory


def _valid_aws_cfg(*, endpoint_url: str | None = None) -> dict:
    cfg = {
        "kind": "aws-ecs",
        "configured": True,
        "environments": ["staging", "production"],
        "region": "us-east-1",
        "cluster": "prod-ecs-cluster",
        "execution_role_arn": "arn:aws:iam::123456789012:role/ecsTaskExecutionRole",
        "task_role_arn": "arn:aws:iam::123456789012:role/ecsTaskRuntimeRole",
        "repository": "123456789012.dkr.ecr.us-east-1.amazonaws.com/sample-app",
        "cpu": "256",
        "memory": "512",
        "vpc": {"subnets": ["subnet-1111"], "security_groups": ["sg-2222"], "assign_public_ip": False},
        "env": {"LOG_LEVEL": "info"},
        "secrets": [{"name": "DB_PASS", "ref": "sm:prod/db-pass"}],
        "rules": {"regions": ["us-east-1", "eu-north-1"], "tls": "required"},
    }
    if endpoint_url:
        cfg["endpoint_url"] = endpoint_url
    return cfg


class AwsEcsRoadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-aws-")).resolve()
        self.addCleanup(rmtree, self.tmp)
        self.factory = Factory(self.tmp / "home")
        self.project = self.factory.new_project("Sample Service", mode="mixed", maturity="pilot")

    def test_FR_AWS1_AC_1_config_validation_catches_secrets_and_bad_roles(self) -> None:
        self.assertEqual(config_problems(_valid_aws_cfg()), [])
        self.assertEqual(config_problems(_valid_aws_cfg(endpoint_url="http://127.0.0.1:4566")), [])

        bad = _valid_aws_cfg(endpoint_url="http://169.254.169.254/latest")
        bad["execution_role_arn"] = "not-an-arn"
        bad["secrets"] = [{"name": "API_KEY", "ref": "sm:x", "value": "literal"}]
        bad["env"] = {"API_SECRET": "oops"}
        probs = config_problems(bad)
        self.assertTrue(any("execution_role_arn" in p for p in probs))
        self.assertTrue(any("carries a value" in p for p in probs))
        self.assertTrue(any("looks secret" in p for p in probs))
        self.assertTrue(any("endpoint_url" in p for p in probs))

    def test_FR_AWS1_AC_2_render_and_validate_ecs_package_without_calling_aws(self) -> None:
        cfg = _valid_aws_cfg(endpoint_url="http://127.0.0.1:4566")
        self.assertIn("aws-ecs", roads.KINDS)
        paved = PavedRoads({"schema": roads.SCHEMA, "roads": {"aws-main": cfg}})
        self.assertEqual(paved.problems, [])

        calls: list[list[str]] = []
        aws_cli = AwsCLI(runner=lambda argv, _t: (calls.append(argv) or 0, "{}", ""))
        road = AwsEcsRoad("aws-main", cfg, aws=aws_cli)
        rev = "a" * 40
        art = road.build(self.project, rev)
        pkg = road.package(self.project, env="staging", slot="current", release=1, revision=rev, artifact=art)
        self.assertEqual(calls, [])
        self.assertEqual(validate_package(pkg), [])
        self.assertEqual(validate_ecs(pkg), [])
        rendered = pkg["rendered"]
        self.assertEqual(rendered["format"], "aws-ecs-yaml")
        self.assertEqual(rendered["model"]["networkMode"], "awsvpc")
        self.assertIn("--endpoint-url", rendered["commands"][0])

    def test_FR_AWS1_AC_3_deploy_with_fake_aws_and_portability_is_honest(self) -> None:
        cfg = _valid_aws_cfg(endpoint_url="http://127.0.0.1:4566")
        calls: list[list[str]] = []
        aws_cli = AwsCLI(runner=lambda argv, _t: (calls.append(argv) or 0, "{}", ""))
        road = AwsEcsRoad("aws-main", cfg, aws=aws_cli)
        rev = "b" * 40
        pkg = road.package(self.project, env="staging", slot="current", release=1, revision=rev,
                           artifact=road.build(self.project, rev))
        state = road.deploy(self.project, pkg)
        self.assertEqual(state["kind"], "aws-ecs")
        self.assertEqual(len(calls), 2)
        self.assertEqual(road.stop(self.project, "staging", "current")["kind"], "aws-ecs")
        self.assertIn("aws-ecs", FACTORY_RUN)
        self.assertIn("aws-ecs", UNVERIFIED)
        gmap = governance_map("aws-ecs", {"digest": True})
        self.assertTrue(all("UNVERIFIED" in row["why"] for row in gmap if row["guarantee"] == "evals"))


if __name__ == "__main__":
    unittest.main()
