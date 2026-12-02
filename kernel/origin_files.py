"""What a project's own files say about how it is built and where it is deployed, for kernel/project_origin.py.

Read by rule from the files themselves, never by a model and never by running anything:

- **CI**: the provider each pipeline file names (GitHub Actions workflows, GitLab CI, Azure Pipelines, CircleCI,
  Jenkins, Bitbucket Pipelines). A GitHub workflow is read line by line for its name, what triggers it, the
  runners its jobs ask for (``runs-on``, a self-hosted runner's labels resolved to a machine in
  kernel/machines.py), its deploy jobs and the environments they deploy to;
- **deploy targets**: infrastructure as code and deployment notes: Terraform (its providers, modules and the
  environments its folders name), AWS CDK, SAM and CloudFormation, Azure Bicep and azd, Pulumi, Serverless,
  Dockerfiles and Compose files, Helm and Kustomize, platform files (Fly.io, Vercel, Netlify, Render, App Engine,
  Cloud Build, a Procfile) and DEPLOY.md or a deployment page in docs/.

A ``Tree`` is one source's files: a folder on this machine walked where it is (dependencies, build output and
caches skipped), or the project's own mirror (``repo.git``) at a revision when the folder is not here. Nothing is
written anywhere; a file that cannot be read gives nothing, never a guess.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

from kernel import machines
from kernel.material_git import git
from kernel.material_kinds import SKIP_DIRS

MAX_DEPTH = 8                   # apps/game/infra/terraform/environments/dev/main.tf is seven deep
MAX_FILES = 60000
MAX_TEXT = 64 * 1024
MAX_READ = 80                   # Terraform and template files read for their details, per source
MAX_PATHS = 8
GIT_TIMEOUT = 10
# In-repo issue trackers kept in a dot-folder (beads and the like): the Board reads them as work lists, as the
# Assessment and the signal detector do (sweep SW-board-4).
TRACKER_DIRS = {".beads", ".tasks", ".backlog"}
KEEP_HIDDEN = {".github", ".circleci", ".azure-pipelines", ".gitlab"} | TRACKER_DIRS
# Files under these folders are examples, test fixtures or old output, never the project's own deploy target.
NOT_DEPLOYED = {"fixtures", "testdata", "__fixtures__", "test-fixtures", "archive", "_archive", "examples"}
ENV_DIRS = {"environments", "envs", "env", "stages", "stacks"}
DEPLOY_JOB = re.compile(r"deploy|release|publish|provision", re.I)
HOSTED = re.compile(r"(ubuntu|windows|macos)-(latest|\d[\w.]*)\Z")
_TF_PROVIDER = re.compile(r'^\s*provider\s+"([\w-]+)"', re.M)
_TF_SOURCE = re.compile(r'^\s*source\s*=\s*"(?:[\w.-]+/)?[\w-]+/([\w-]+)"', re.M)
CFN_NAMES = ("template.yaml", "template.yml", "samconfig.toml")
CFN_ENDINGS = (".template.json", ".template.yaml", ".cfn.yaml")
_WORD = re.compile(r"['\"]?[\w-]+['\"]?\Z")
_CFN = re.compile(r"AWSTemplateFormatVersion|AWS::Serverless|Type:\s*AWS::")


class Tree:
    """One source's files, as paths relative to its top with forward slashes, and their text on request."""

    def __init__(self, root: Path, *, rev: str | None = None) -> None:
        self.root, self.rev, self.truncated = root, rev, False
        self.files: list[str] = self._listed_git() if rev else self._walked()

    def _walked(self) -> list[str]:
        out: list[str] = []
        top = len(self.root.parts)
        for here, dirs, names in os.walk(self.root):
            depth = len(Path(here).parts) - top
            dirs[:] = [] if depth >= MAX_DEPTH else sorted(
                d for d in dirs if d not in SKIP_DIRS and (not d.startswith(".") or d in KEEP_HIDDEN))
            rel = Path(here).relative_to(self.root).as_posix()
            out.extend(n if rel == "." else f"{rel}/{n}" for n in sorted(names))
            if len(out) >= MAX_FILES:
                self.truncated = True
                return out[:MAX_FILES]
        return out

    def _listed_git(self) -> list[str]:
        listing = git(self.root, "ls-tree", "-r", "-z", "--name-only", "--full-tree", str(self.rev),
                      timeout=GIT_TIMEOUT) or ""
        keep = [p for p in listing.split("\0") if p and _walkable(p)]
        self.truncated = len(keep) > MAX_FILES
        return keep[:MAX_FILES]

    def text(self, rel: str) -> str:
        """The file's first MAX_TEXT characters, or "" when it cannot be read."""
        if self.rev:
            return (git(self.root, "show", f"{self.rev}:{rel}", timeout=GIT_TIMEOUT) or "")[:MAX_TEXT]
        try:
            with (self.root / rel).open("r", encoding="utf-8", errors="replace") as fh:
                return fh.read(MAX_TEXT)
        except OSError:
            return ""


def _walkable(rel: str) -> bool:
    """Whether a mirror's path is one a folder walk would reach (the same skips and depth)."""
    dirs = rel.split("/")[:-1]
    return len(dirs) <= MAX_DEPTH and not any(
        d in SKIP_DIRS or (d.startswith(".") and d not in KEEP_HIDDEN) for d in dirs)


# -- CI ---------------------------------------------------------------------------------------------------------

CI_FILES: tuple[tuple[str, str, Callable[[str], bool]], ...] = (
    ("github_actions", "GitHub Actions",
     lambda p: p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml")) and p.count("/") == 2),
    ("gitlab_ci", "GitLab CI", lambda p: p == ".gitlab-ci.yml"),
    ("azure_pipelines", "Azure Pipelines",
     lambda p: p in ("azure-pipelines.yml", "azure-pipelines.yaml") or p.startswith(".azure-pipelines/")),
    ("circleci", "CircleCI", lambda p: p == ".circleci/config.yml"),
    ("jenkins", "Jenkins", lambda p: p == "Jenkinsfile"),
    ("bitbucket", "Bitbucket Pipelines", lambda p: p == "bitbucket-pipelines.yml"),
)


def _inline_list(value: str) -> list[str]:
    text = value.split("#", 1)[0].strip().strip("[]")
    return [v.strip().strip("'\"") for v in text.split(",") if v.strip().strip("'\"")]


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _block_items(lines: list[str], start: int, indent: int) -> list[str]:
    """The ``- item`` or ``key:`` children one level under line ``start`` (deeper lines are skipped)."""
    out, child, i = [], None, start + 1
    while i < len(lines) and (not lines[i].strip() or _indent(lines[i]) > indent):
        item, here = lines[i].strip(), _indent(lines[i])
        i += 1
        if not item or item.startswith("#"):
            continue
        child = here if child is None else child
        if here != child:
            continue
        if item.startswith("- "):
            out.append(item[2:].split("#", 1)[0].strip().strip("'\""))
        elif re.match(r"['\"]?[\w-]+['\"]?:", item):
            out.append(item.split(":", 1)[0].strip("'\""))
    return out


def _keyed(lines: list[str], key: str) -> list[tuple[int, int, str]]:
    """Every ``key:`` line as (line number, its indent, the value after the colon)."""
    pat = re.compile(rf"^(\s*)['\"]?{key}['\"]?:\s*(.*)$")
    return [(i, len(m.group(1)), m.group(2).strip()) for i, line in enumerate(lines) if (m := pat.match(line))]


def _values(lines: list[str], key: str) -> list[list[str]]:
    """Each ``key:``'s values, inline (``[a, b]`` or ``a``) or as the block below it."""
    out = []
    for i, indent, value in _keyed(lines, key):
        out.append(_inline_list(value) if value else _block_items(lines, i, indent))
    return out


def _runner(labels: list[str], rows: list[dict[str, Any]], factory: Any) -> dict[str, Any]:
    if any("${{" in x for x in labels):
        return {"labels": labels, "hosted": "expression", "machine": None}
    if "self-hosted" not in labels:
        return {"labels": labels, "hosted": "github" if any(HOSTED.match(x) for x in labels) else "named",
                "machine": None}
    found = next((m for x in labels if (m := machines.resolve(factory, x, rows=rows))), None)
    return {"labels": labels, "hosted": "self-hosted", "machine": found["name"] if found else None}


def _top(lines: list[str], key: str) -> list[str]:
    """A top-level key's values: inline (``on: [push, pull_request]``) or the keys and items one level under it."""
    at = next(((i, v) for i, ind, v in _keyed(lines, key) if ind == 0), None)
    if at is None:
        return []
    return _inline_list(at[1]) if at[1] else _block_items(lines, at[0], 0)


def _runners(lines: list[str], rows: list[dict[str, Any]], factory: Any) -> list[dict[str, Any]]:
    out, seen = [], set()
    for labels in _values(lines, "runs-on"):
        if labels and tuple(labels) not in seen:
            seen.add(tuple(labels))
            out.append(_runner(labels, rows, factory))
    return out


def workflow(text: str, rel: str, factory: Any, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """One GitHub workflow, read line by line: its name, triggers, runners, deploy jobs and environments."""
    lines = text.splitlines()
    name = next((v.strip("'\"") for i, ind, v in _keyed(lines, "name") if ind == 0 and v), PurePosixPath(rel).stem)
    jobs = _top(lines, "jobs")
    envs = sorted({v.strip("'\"") for _, _, v in _keyed(lines, "environment") if _WORD.match(v)})
    return {"file": rel, "name": name[:120], "triggers": _top(lines, "on")[:12], "jobs": jobs[:30],
            "runners": _runners(lines, rows, factory), "deploy_jobs": [j for j in jobs if DEPLOY_JOB.search(j)],
            "environments": envs}


def ci(tree: Tree, factory: Any) -> list[dict[str, Any]]:
    """Every CI provider the source's files name, with its files (and, for GitHub, each workflow read)."""
    rows = machines.listed(factory)
    out = []
    for kind, label, matches in CI_FILES:
        files = [p for p in tree.files if matches(p)]
        if not files:
            continue
        row: dict[str, Any] = {"kind": kind, "label": label, "files": files[:30]}
        if kind == "github_actions":
            row["workflows"] = [workflow(tree.text(f), f, factory, rows) for f in files[:30]]
        out.append(row)
    return out


# -- deploy targets ---------------------------------------------------------------------------------------------

def _named(*names: str) -> Callable[[str, str], bool]:
    return lambda name, rel: name in names


DEPLOY_FILES: tuple[tuple[str, str, Callable[[str, str], bool]], ...] = (
    ("cdk", "AWS CDK", _named("cdk.json")),
    ("bicep", "Azure Bicep", lambda name, rel: name.endswith(".bicep")),
    ("azd", "Azure Developer CLI", _named("azure.yaml", "azure.yml")),
    ("pulumi", "Pulumi", _named("pulumi.yaml", "pulumi.yml")),
    ("serverless", "Serverless Framework", _named("serverless.yml", "serverless.yaml")),
    ("dockerfile", "Dockerfile",
     lambda name, rel: name == "dockerfile" or name.startswith("dockerfile.") or name.endswith(".dockerfile")),
    ("compose", "Docker Compose",
     lambda name, rel: re.match(r"(docker-)?compose([.\w-]*)?\.ya?ml\Z", name) is not None),
    ("helm", "Helm chart", _named("chart.yaml")),
    ("kustomize", "Kustomize", _named("kustomization.yaml", "kustomization.yml")),
    ("fly", "Fly.io", _named("fly.toml")),
    ("vercel", "Vercel", _named("vercel.json")),
    ("netlify", "Netlify", _named("netlify.toml")),
    ("render", "Render", _named("render.yaml")),
    ("app_engine", "Google App Engine", _named("app.yaml")),
    ("cloud_build", "Google Cloud Build", _named("cloudbuild.yaml", "cloudbuild.yml")),
    ("procfile", "Procfile (Heroku-style)", _named("procfile")),
    ("deploy_doc", "Deployment notes",
     lambda name, rel: name in ("deploy.md", "deployment.md", "deploying.md")
     or (rel.lower().startswith("docs/") and name.endswith(".md") and "deploy" in name)),
)


def _terraform(tree: Tree, files: list[str]) -> dict[str, Any]:
    providers: set[str] = set()
    for rel in files[:MAX_READ]:
        text = tree.text(rel)
        providers.update(_TF_PROVIDER.findall(text))
        providers.update(_TF_SOURCE.findall(text))
    envs, modules = set(), set()
    for rel in files:
        parts = rel.split("/")[:-1]
        for a, b in zip(parts, parts[1:]):
            if a.lower() in ENV_DIRS:
                envs.add(b)
            elif a.lower() == "modules":
                modules.add(b)
    return {"providers": sorted(providers), "environments": sorted(envs), "modules": sorted(modules)}


def _target(kind: str, label: str, files: list[str], **detail: Any) -> dict[str, Any]:
    dirs = sorted({str(PurePosixPath(f).parent) for f in files})
    return {"kind": kind, "label": label, "paths": files[:MAX_PATHS], "count": len(files),
            "dirs": [d for d in dirs if d != "."][:MAX_PATHS]} | ({"detail": detail} if detail else {})


def _read_targets(tree: Tree, found: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """The targets whose files are read for what they say: Terraform, and CloudFormation or SAM templates."""
    out = []
    tf = [p for _, p in found if p.endswith(".tf")]
    if tf:
        out.append(_target("terraform", "Terraform", tf, **_terraform(tree, tf)))
    templates = [p for name, p in found if name in CFN_NAMES or p.lower().endswith(CFN_ENDINGS)]
    cfn = [p for p in templates[:MAX_READ] if p.endswith("samconfig.toml") or _CFN.search(tree.text(p))]
    if cfn:
        out.append(_target("cloudformation", "AWS CloudFormation / SAM", cfn))
    return out


def _workflow_targets(ci_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_target("workflow", "Deploy workflow", [w["file"]], jobs=w["deploy_jobs"], environments=w["environments"])
            for row in ci_rows for w in row.get("workflows") or [] if w["deploy_jobs"]]


# A file can be a deploy target only when its lower-case name is one of these, or ends or starts so: the matchers
# above run on these few files only, never on every file of a tree of sixty thousand (FR-PRF1).
_NAMED = {"cdk.json", "azure.yaml", "azure.yml", "pulumi.yaml", "pulumi.yml", "serverless.yml", "serverless.yaml",
          "chart.yaml", "kustomization.yaml", "kustomization.yml", "fly.toml", "vercel.json", "netlify.toml",
          "render.yaml", "app.yaml", "cloudbuild.yaml", "cloudbuild.yml", "procfile", *CFN_NAMES}
_ENDS = (".bicep", ".dockerfile", ".md", ".yml", ".yaml", ".tf", *CFN_ENDINGS)


def _may_deploy(name: str) -> bool:
    return name in _NAMED or name.endswith(_ENDS) or name.startswith("dockerfile")


def candidates(files: list[str]) -> list[tuple[str, str]]:
    """(lower-case name, path) of the files that may declare a deploy target, outside examples and fixtures."""
    out = []
    for p in files:
        cut = p.rfind("/")
        name = p[cut + 1:].lower()
        if _may_deploy(name) and (cut < 0 or not NOT_DEPLOYED.intersection(p[:cut].lower().split("/"))):
            out.append((name, p))
    return out


def deploy_targets(tree: Tree, ci_rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The deploy targets the source's own files declare, with where they are and what they say (examples, test
    fixtures and archived output left out)."""
    found = candidates(tree.files)
    named = [_target(kind, label, hit) for kind, label, matches in DEPLOY_FILES
             if (hit := [p for name, p in found if matches(name, p)])]
    return _read_targets(tree, found) + named + _workflow_targets(ci_rows or [])


__all__ = ["Tree", "ci", "deploy_targets", "workflow"]
