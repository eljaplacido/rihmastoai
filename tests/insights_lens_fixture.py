"""Projects for Insights per persona (FR-INS2): a small game adopted from a local repository, and a plain project.

The game's repository states its behaviours in ``data/laws/<part>.json``, runs a multiplayer server (a Dockerfile
that starts from the Nakama image), declares Terraform environments dev, test and prod on Google Cloud with a
Cloud SQL module, has network code, and keeps a demo container that is not where it runs. Its ``ford`` part changed
a week before the test's clock (2026-11-22), the others did not. The project's own records are written as Rihmasto
keeps them: what its sources say (``native_read.json``, with one open issue about the ford and one tied to no part),
its code areas and their activity (``areas.json``), and an assessment with a test fixture's token and a container
that runs as root. No network, no model; nothing is written into the repository.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest import mock

TITLE = "Harbour Quest"
PLAIN = "Garden ledger"
OLD, RECENT = "2026-10-01T10:00:00+00:00", "2026-11-15T10:00:00+00:00"
NOT_RUN = {"verdict": "not measured", "reason": "not run in this test", "meaning": "", "runs": []}
FILES = {
    "data/laws/ford.json": '{"laws": [{"id": "ford.followers_keep_up"}, {"id": "ford.gate_opens"}]}\n',
    "data/laws/sea.json": '{"laws": [{"id": "sea.waves_calm"}]}\n',
    "data/laws/carts.json": '{"laws": [{"id": "carts.wheels_turn"}]}\n',
    "tests/ford/ford_test.gd": "extends Node\n",
    "server/docker/Dockerfile": "FROM heroiclabs/nakama:3.24.0\nCOPY modules /nakama/data/modules\n",
    "infra/terraform/environments/dev/main.tf": 'provider "google" {}\nmodule "db" { source = "../../modules/cloudsql" }\n',
    "infra/terraform/environments/test/main.tf": 'provider "google" {}\n',
    "infra/terraform/environments/prod/main.tf": 'provider "google" {}\n',
    "infra/terraform/modules/cloudsql/main.tf": 'resource "google_sql_database_instance" "main" {}\n',
    "scripts/network/client.gd": "extends Node\n",
    "demo/output/app/Dockerfile": "FROM python:3.12\n",
    "README.md": "# Harbour Quest\n",
}
LAWS = [("ford.followers_keep_up", "Two followers keep up with a player walking across the ford", "data/laws/ford.json"),
        ("ford.gate_opens", "The ford gate opens when the river is low", "data/laws/ford.json"),
        ("sea.waves_calm", "The waves calm at dusk", "data/laws/sea.json"),
        ("carts.wheels_turn", "A cart's wheels turn as it moves", "data/laws/carts.json")]


def _repo(root: Path) -> Path:
    from alignment_fixture import git, write

    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    write(root, FILES)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "The game, its server and its infrastructure", when=OLD)
    write(root, {"data/laws/ford.json": FILES["data/laws/ford.json"].replace("gate_opens", "gate_opens_low"),
                 "tests/ford/ford_test.gd": "extends Node\n# the gate\n"})
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "The ford's gate", when=RECENT)
    return root


def _records(project: Any) -> None:
    from kernel import areas

    project.write("itops.json", {"types": ["game"]})
    project.write("native_read.json", {
        "at": "2026-11-21T10:00:00Z", "revision": "a" * 40,
        "requirements": [{"ref": ref, "title": said, "statement": said, "tests": [f"tests/{ref.split('.')[0]}"],
                          "path": path, "line": n + 1, "source": "SRC-1"} for n, (ref, said, path) in enumerate(LAWS)],
        "findings": [{"id": "ford.followers-stuck", "title": "Followers get stuck at the ford gate", "status": "open",
                      "path": "docs/issues.jsonl", "line": 3, "source": "SRC-2"},
                     {"id": "r2.menu", "title": "The main menu flickers", "status": "open",
                      "path": "docs/issues.jsonl", "line": 4, "source": "SRC-2"},
                     {"id": "sea.old", "title": "Old wave bug", "status": "fixed", "path": "docs/issues.jsonl",
                      "line": 1, "source": "SRC-2"}]})
    project.write("areas.json", areas.take(project, now=project.factory.clock.now().timestamp()))   # by rule
    project.write("assessments/index.json", [{"id": "AS-1", "at": "2026-11-20T10:00:00Z"}])
    project.write("assessments/AS-1.json", {"id": "AS-1", "checks": [
        {"key": "security.RT-SECRET-PATTERN:tests/network/fixtures/auth.json:1", "id": "F-1", "perspective": "security",
         "verdict": "failed", "severity": "info", "title": "Credential with a known format in the source",
         "evidence": [{"file": "tests/network/fixtures/auth.json", "line": 2, "text": '"token": "example-token"'}]},
        {"key": "security.RT-DOCKER-ROOT:server/docker/Dockerfile:1", "id": "F-2", "perspective": "security",
         "verdict": "failed", "severity": "medium", "title": "Container runs as root",
         "evidence": [{"file": "server/docker/Dockerfile", "line": 1, "text": "FROM heroiclabs/nakama:3.24.0"}],
         "suggestion": "Create a user and switch to it"}]})


def game(case: Any) -> Any:
    """The adopted game in the case's factory, adopted once, with its records."""
    from kernel.adopt import adopt

    found = [p for p in case.factory.projects() if p.meta.get("title") == TITLE]
    if found:
        return found[0]
    repo = _repo(case.tmp / "harbour-quest")
    with mock.patch("kernel.adopt.characterise", return_value=NOT_RUN):
        project = adopt(case.factory, TITLE, source=str(repo), intent="maintain", person="Aino Example",
                        persona="developer")
    _records(project)
    return project


def plain(case: Any) -> Any:
    """A project built here, with no code, no source and no assessment."""
    found = [p for p in case.factory.projects() if p.meta.get("title") == PLAIN]
    return found[0] if found else case.factory.new_project(PLAIN)


def clear() -> None:
    """Forget what the readers keep between calls (a test changes the records under them)."""
    from kernel import insights_infra, insights_playtest, project_origin

    insights_infra.clear_cache()
    insights_playtest.clear_cache()
    project_origin.clear_cache()
