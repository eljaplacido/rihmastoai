"""The `aws-ecs` paved road: a product on Amazon ECS (Fargate), rendered and validated cleanly (FR-AWS1).

IT configures the road in `paved_roads.json` (`region`, `cluster`, `execution_role_arn`, `task_role_arn`,
`repository`, optional `endpoint_url` pointing to a loopback Floci AWS emulator for dry runs, `subnets`,
`security_groups`, `cpu`, `memory`, `env`, `secrets`, `rules`).
For every deploy package, the road renders an ECS Fargate Task Definition (`task-definition.yaml` / model)
and exact `aws` CLI command plan, and validates them without calling AWS. Deployment runs only when IT
marked the road configured, its entry has no problems, and `aws` CLI is present on PATH.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterable
from typing import Any

from kernel.roads import (
    APP_PORT,
    CONTAINER_DATA,
    CONTAINER_TRAFFIC,
    Road,
    RoadError,
    _clear_slot,
    _save_slot,
    azure_app_name,
    from_yaml,
    slot_state,
    to_yaml,
    wait_healthy,
)

KIND = "aws-ecs"
REGION = re.compile(r"[a-z]{2}(?:-gov)?-[a-z]+-\d+\Z")
CLUSTER = re.compile(r"[A-Za-z0-9_-]{1,255}\Z")
ROLE_ARN = re.compile(r"arn:aws[a-z-]*:iam::\d{12}:role/[A-Za-z0-9_+=,.@/-]{1,128}\Z")
REPO = re.compile(r"(?:\d{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com/)?[a-z0-9][a-z0-9._/-]{0,127}\Z")
SECRET_REF = re.compile(r"(?:arn:aws[a-z-]*:(?:secretsmanager|ssm):[^:\s]+:\d{12}:[^\s]+|sm:[A-Za-z0-9/_-]{1,255})\Z")
SECRET_WORD = re.compile(r"(?i)(secret|passw|token|api[_-]?key|private[_-]?key|connection[_-]?string|credential)")
CPU_MEMORY = {"256": ("512", "1024", "2048"), "512": ("1024", "2048", "3072", "4096"),
              "1024": ("2048", "4096", "8192"), "2048": ("4096", "8192", "16384")}
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


class AwsCLI:
    """The `aws` CLI on the deploying host, with injectable runner for offline tests."""

    def __init__(self, binary: str = "aws", *, runner: Any = None, timeout: float = 900) -> None:
        self.binary, self.runner, self.timeout = binary, runner, timeout

    def available(self) -> bool:
        return self.runner is not None or shutil.which(self.binary) is not None

    def run(self, argv: list[str], *, check: bool = True, timeout: float | None = None) -> tuple[int, str]:
        full = [self.binary, *(str(a) for a in argv[1:])] if argv and argv[0] == self.binary else [self.binary, *argv]
        if self.runner is not None:
            code, out, err = self.runner(full, timeout or self.timeout)
        else:
            exe = shutil.which(self.binary)
            if exe is None:
                raise RoadError("the aws CLI is not on PATH on the deploying host", {"argv": full})
            proc = subprocess.run([exe, *full[1:]], capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout or self.timeout, stdin=subprocess.DEVNULL)
            code, out, err = proc.returncode, proc.stdout or "", proc.stderr or ""
        if check and code != 0:
            raise RoadError(f"{' '.join(full[:4])} failed (exit {code})",
                            {"argv": full, "exit": code, "stderr": err[-2000:]})
        return code, out

    def json(self, argv: list[str], *, timeout: float | None = None) -> Any:
        _, out = self.run(argv, timeout=timeout)
        try:
            return json.loads(out) if out.strip() else None
        except json.JSONDecodeError:
            raise RoadError(f"{' '.join(argv[:4])} did not answer JSON", {"argv": argv}) from None


def _check_env_items(items: object, problems: list[str]) -> None:
    if items is None:
        return
    if not isinstance(items, dict):
        problems.append("env must be an object of NAME -> value")
        return
    for k, v in items.items():
        if SECRET_WORD.search(str(k)):
            problems.append(f"plain env variable {k!r} looks secret; move it to secrets")
        if not isinstance(v, (str, int, float)):
            problems.append(f"env variable {k!r} must be a scalar value")


def _check_secrets(secrets: object, problems: list[str]) -> None:
    if secrets is None:
        return
    if not isinstance(secrets, list):
        problems.append("secrets must be a list of {name, ref}")
        return
    for item in secrets:
        if not isinstance(item, dict) or not item.get("name"):
            problems.append("every secret entry must name a variable")
            continue
        if "value" in item:
            problems.append(f"secret {item['name']} carries a value; use a Secrets Manager / SSM ref only")
        ref = str(item.get("ref") or "")
        if not SECRET_REF.match(ref):
            problems.append(f"secret {item['name']} ref must be arn:aws:secretsmanager/ssm:... or sm:<name>")


def _check_vpc(vpc: object, problems: list[str]) -> None:
    if not isinstance(vpc, dict):
        problems.append("vpc must name subnets and security_groups")
        return
    subnets = vpc.get("subnets")
    sgs = vpc.get("security_groups")
    if not isinstance(subnets, list) or not subnets or not all(isinstance(s, str) and s for s in subnets):
        problems.append("vpc.subnets must list one or more subnet ids")
    if not isinstance(sgs, list) or not sgs or not all(isinstance(g, str) and g for g in sgs):
        problems.append("vpc.security_groups must list one or more security group ids")


def _check_roles_and_repo(cfg: dict[str, Any], problems: list[str]) -> str:
    region = str(cfg.get("region") or "")
    if not REGION.match(region):
        problems.append("region must be an AWS region such as us-east-1 or eu-north-1")
    if not CLUSTER.match(str(cfg.get("cluster") or "")):
        problems.append("cluster must name an ECS cluster")
    if not ROLE_ARN.match(str(cfg.get("execution_role_arn") or "")):
        problems.append("execution_role_arn must be an IAM role ARN")
    if cfg.get("task_role_arn") and not ROLE_ARN.match(str(cfg.get("task_role_arn"))):
        problems.append("task_role_arn must be an IAM role ARN")
    if not REPO.match(str(cfg.get("repository") or "")):
        problems.append("repository must name an ECR repository name or URI")
    return region


def _check_runtime(cfg: dict[str, Any], region: str, problems: list[str]) -> None:
    cpu, mem = str(cfg.get("cpu") or "256"), str(cfg.get("memory") or "512")
    if cpu not in CPU_MEMORY or mem not in CPU_MEMORY[cpu]:
        problems.append(f"cpu {cpu!r} / memory {mem!r} is not a valid Fargate pair")
    rules = cfg.get("rules") or {}
    if isinstance(rules, dict) and rules.get("regions") and region not in rules["regions"]:
        problems.append(f"region {region!r} is not among the road's allowed regions")
    ep = str(cfg.get("endpoint_url") or "")
    if ep and not (ep.startswith("https://") or any(h in ep for h in LOOPBACK_HOSTS)):
        problems.append("endpoint_url must be https (plain http allowed only on loopback emulators)")


def config_problems(cfg: dict[str, Any]) -> list[str]:
    """Validate an ``aws-ecs`` road configuration without calling AWS."""
    problems: list[str] = []
    region = _check_roles_and_repo(cfg, problems)
    _check_runtime(cfg, region, problems)
    _check_vpc(cfg.get("vpc"), problems)
    _check_env_items(cfg.get("env"), problems)
    _check_secrets(cfg.get("secrets"), problems)
    return problems


def task_family(pid: str, env: str, slot: str) -> str:
    """Short ECS family / service name safe for AWS naming limits."""
    return azure_app_name(pid, env, slot)


def _secret_value_from(ref: str, region: str) -> str:
    if ref.startswith("arn:aws"):
        return ref
    secret = ref.removeprefix("sm:")
    return f"arn:aws:secretsmanager:{region}:000000000000:secret:{secret}"


def _ecs_model(cfg: dict[str, Any], pkg: dict[str, Any]) -> dict[str, Any]:
    env = pkg["environment"]
    slot = pkg["slot"]
    pid = pkg["project"]
    family = task_family(pid, env, slot)
    region = str(cfg.get("region") or "us-east-1")
    settings = pkg.get("settings") or {}
    env_items = [{"name": k, "value": str(v)} for k, v in sorted({**settings, **(cfg.get("env") or {})}.items())]
    sec_items = [{"name": s["name"], "valueFrom": _secret_value_from(str(s["ref"]), region)}
                 for s in (pkg.get("secrets") or []) if isinstance(s, dict) and s.get("ref")]
    container: dict[str, Any] = {
        "name": family,
        "image": pkg["artifact"]["ref"],
        "essential": True,
        "portMappings": [{"containerPort": int(settings.get("PORT") or APP_PORT), "protocol": "tcp"}],
        "environment": env_items,
        "secrets": sec_items,
        "logConfiguration": {
            "logDriver": "awslogs",
            "options": {"awslogs-group": f"/ecs/{family}", "awslogs-region": region, "awslogs-stream-prefix": slot},
        },
    }
    model: dict[str, Any] = {
        "family": family,
        "networkMode": "awsvpc",
        "requiresCompatibilities": ["FARGATE"],
        "cpu": str(cfg.get("cpu") or "256"),
        "memory": str(cfg.get("memory") or "512"),
        "executionRoleArn": str(cfg.get("execution_role_arn") or ""),
        "containerDefinitions": [container],
    }
    if cfg.get("task_role_arn"):
        model["taskRoleArn"] = str(cfg["task_role_arn"])
    return model


def _commands(cfg: dict[str, Any], model: dict[str, Any]) -> list[list[str]]:
    region = str(cfg.get("region") or "us-east-1")
    cluster = str(cfg.get("cluster") or "")
    ep_flag = ["--endpoint-url", str(cfg["endpoint_url"])] if cfg.get("endpoint_url") else []
    vpc = cfg.get("vpc") or {}
    subnets = ",".join(vpc.get("subnets") or [])
    sgs = ",".join(vpc.get("security_groups") or [])
    assign = "ENABLED" if vpc.get("assign_public_ip") else "DISABLED"
    net_cfg = f"awsvpcConfiguration={{subnets=[{subnets}],securityGroups=[{sgs}],assignPublicIp={assign}}}"
    return [
        ["aws", *ep_flag, "ecs", "register-task-definition", "--region", region, "--cli-input-json", "file://task.json"],
        ["aws", *ep_flag, "ecs", "update-service", "--region", region, "--cluster", cluster,
         "--service", model["family"], "--task-definition", model["family"], "--network-configuration", net_cfg],
    ]


def _check_container(containers: object, problems: list[str]) -> None:
    if not isinstance(containers, list) or not containers:
        problems.append("containerDefinitions must contain at least one container")
        return
    for item in containers[0].get("environment") or []:
        if SECRET_WORD.search(str(item.get("name") or "")):
            problems.append(f"container env {item.get('name')} looks secret; move it to Secrets Manager")
    for sec in containers[0].get("secrets") or []:
        if "value" in sec or not str(sec.get("valueFrom") or "").startswith("arn:aws"):
            problems.append(f"container secret {sec.get('name')} must use a Secrets Manager/SSM ARN valueFrom")


def validate_ecs(pkg: dict[str, Any]) -> list[str]:
    """Validate a rendered ``aws-ecs`` package without touching AWS."""
    rendered = pkg.get("rendered") or {}
    model, text = rendered.get("model"), rendered.get("yaml")
    if not isinstance(model, dict) or not isinstance(text, str):
        return ["the AWS ECS package has no rendered model and YAML"]
    problems: list[str] = []
    try:
        if from_yaml(text) != model:
            problems.append("the rendered AWS ECS YAML does not read back as the model")
    except ValueError as exc:
        problems.append(f"the rendered AWS ECS YAML does not parse: {exc}")
    if model.get("networkMode") != "awsvpc":
        problems.append("networkMode must be awsvpc")
    if model.get("requiresCompatibilities") != ["FARGATE"]:
        problems.append("requiresCompatibilities must be ['FARGATE']")
    if not ROLE_ARN.match(str(model.get("executionRoleArn") or "")):
        problems.append("executionRoleArn must be a valid IAM role ARN")
    _check_container(model.get("containerDefinitions"), problems)
    return problems


class AwsEcsRoad(Road):
    """Paved road targeting Amazon ECS (Fargate), with optional loopback Floci endpoint."""

    kind = KIND

    def __init__(self, name: str, cfg: dict[str, Any], *, aws: AwsCLI | None = None) -> None:
        super().__init__(name, cfg)
        self.aws = aws or AwsCLI()

    def missing(self) -> list[str]:
        out = config_problems(self.cfg)
        if not self.aws.available():
            out.append("the aws CLI is not on PATH on the deploying host")
        return out

    def settings(self, project: Any, env: str, slot: str, revision: str) -> dict[str, str]:
        return {
            "APP_VERSION": revision[:12],
            "PORT": str(APP_PORT),
            "DATA_DIR": CONTAINER_DATA,
            "TRAFFIC_LOG": CONTAINER_TRAFFIC,
            "AWS_REGION": str(self.cfg.get("region") or "us-east-1"),
        }

    def target(self, project: Any, env: str, slot: str, release: int, revision: str,
               artifact: dict[str, Any]) -> dict[str, Any]:
        return {
            "region": self.cfg.get("region"),
            "cluster": self.cfg.get("cluster"),
            "family": task_family(project.pid, env, slot),
            "endpoint_url": self.cfg.get("endpoint_url"),
        }

    def render(self, project: Any, pkg: dict[str, Any]) -> None:
        model = _ecs_model(self.cfg, pkg)
        pkg["rendered"] = {
            "format": "aws-ecs-yaml",
            "model": model,
            "yaml": to_yaml(model),
            "commands": _commands(self.cfg, model),
        }

    def build(self, project: Any, revision: str) -> dict[str, Any]:
        repo = str(self.cfg.get("repository") or "rihmasto-app")
        return {"type": "image", "ref": f"{repo}:{revision[:12]}", "tag": revision[:12]}

    def deploy(self, project: Any, package: dict[str, Any]) -> dict[str, Any]:
        why = self.missing()
        if why:
            raise RoadError("; ".join(why), {"road": self.name, "missing": why})
        problems = validate_ecs(package)
        if problems:
            raise RoadError("; ".join(problems), {"problems": problems})
        rendered = package.get("rendered") or {}
        cmds: Iterable[list[str]] = rendered.get("commands") or []
        ep = str(self.cfg.get("endpoint_url") or "")
        env = dict(os.environ)
        for cmd in cmds:
            if "--cli-input-json" in cmd:
                task_file = project.path("envs", package["environment"], f"{package['slot']}-task.json")
                task_file.parent.mkdir(parents=True, exist_ok=True)
                task_file.write_text(json.dumps(rendered["model"], indent=2), encoding="utf-8", newline="\n")
                cmd = [f"file://{task_file}" if x == "file://task.json" else x for x in cmd]
            self.aws.run(cmd)
        url = ep or str(self.cfg.get("base_url") or f"http://127.0.0.1:{APP_PORT}")
        state = self._state(project, package, base_url=url, family=rendered["model"]["family"], env_vars=len(env))
        if self.cfg.get("base_url"):
            state["health"] = wait_healthy(url, version=package["revision"][:12])
        _save_slot(project, state)
        return state

    def stop(self, project: Any, env: str, slot: str) -> dict[str, Any] | None:
        state = slot_state(project, env, slot)
        if not state:
            return None
        _clear_slot(project, env, slot)
        return state


__all__ = ["AwsCLI", "AwsEcsRoad", "KIND", "config_problems", "task_family", "validate_ecs"]
