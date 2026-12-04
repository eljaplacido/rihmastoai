"""Fixtures for Gnomon's latest, a change's reach, a failing model endpoint, folders no project claims and detected
integrations (FR-TM3-AC-9/10, FR-MDL1-AC-11..13, FR-PRT1-AC-4..6, FR-ITD1-AC-9), shared by their tests and the
signed-writes registry (tests/test_brief_ln.py, tests/test_access.py)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

COMPOSE = """services:
  db:
    image: postgres:16
    environment:
      POSTGRES_PASSWORD: example
  cache:
    image: redis:7
  app:
    build: .
    environment:
      - ORDERS_DB_URL=postgres://db/orders
"""
ENV_EXAMPLE = "ORDERS_DB_URL=postgres://user:change-me@localhost/orders\nORDERS_DB_PASSWORD=change-me\nPUBLIC_URL=x\n"
REQUIREMENTS = "psycopg[binary]>=3.1\nflask==3.0\n"


def orders_code(root: Path) -> Path:
    """A project's code that connects to a database its plan does not declare: Compose postgres, ORDERS_DB_URL in its
    example environment and the psycopg driver (and a Redis cache, not a declarable kind yet)."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "docker-compose.yml").write_text(COMPOSE, encoding="utf-8")
    (root / ".env.example").write_text(ENV_EXAMPLE, encoding="utf-8")
    (root / "requirements.txt").write_text(REQUIREMENTS, encoding="utf-8")
    return root


def attach(project: Any, folder: Path) -> None:
    """The folder added as the project's part, signed (FR-PRT1): where integration detection reads its files."""
    from kernel import project_parts

    project_parts.add(project, str(folder), person="Aino Example", persona="developer")


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """A folder said not to be a project, on the platform; the planning project's detected database declared on its
    open plan and its Redis cache dismissed. Each signed by a named person."""
    pl = w["planning"]
    attach(pl, orders_code(case.tmp / "room-bookings-code"))
    scratch = case.tmp / "scratch-notes"
    scratch.mkdir(parents=True, exist_ok=True)
    base = f"/api/projects/{pl.pid}/integrations/detected"
    return [
        ("post_unclaimed_dismiss", "POST", "/api/folders/unclaimed/dismiss",
         lambda who, got: {"path": str(scratch), "reason": "my notes", "person": who, "persona": "developer"}),
        ("post_integration_detected_declare", "POST", f"{base}/setting:ORDERS_DB/declare",
         lambda who, got: {"person": who, "persona": "developer"}),
        ("post_integration_detected_dismiss", "POST", f"{base}/image:redis/dismiss",
         lambda who, got: {"reason": "a cache, not a data source", "person": who, "persona": "developer"}),
    ]
