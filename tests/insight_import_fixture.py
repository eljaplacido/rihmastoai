"""A home for insights from elsewhere (FR-INS3, FR-INS4): two projects ("Webshop" and "Orders"), a folder of notes
under a root the cockpit may read (tests/insight_import_fakes.py ``write_notes``), the people who sign, a team home
on request, and the seams of the transports reset after each test. Generic names only."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import insight_import_fakes as fakes  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import source_guard  # noqa: E402
from kernel.insight_import import transport, transport_git  # noqa: E402

DEV = {"person": "Dana Developer", "persona": "developer"}
IT = {"person": "Ilkka IT", "persona": "it"}
OWNER = {"person": "Bo Owner", "persona": "business_owner"}


def strings(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class InsightCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, {source_guard.ROOTS_ENV: str(self.tmp)}))
        for seam, key in ((transport.RUNNER, "sftp"), (transport.OPENER, "https"), (transport.RESOLVE, "dns"),
                          (transport_git.RUNNER, "git")):
            self.enterContext(mock.patch.dict(seam, {key: None}))
        self.shop = self.factory.new_project("Webshop", mode="assume", maturity="demo")
        self.orders = self.factory.new_project("Orders", mode="assume", maturity="demo")
        self.notes = fakes.write_notes(self.tmp / "notes")

    def team(self) -> None:
        """A home with a team (IT among them): machines.editors is IT only."""
        self.enterContext(mock.patch("kernel.teams.is_solo", return_value=False))

    def events(self, project: Any, kind: str) -> list[dict[str, Any]]:
        return [r["event"]["payload"] for r in project.ledger().of_kind(kind)]

    def add_folder(self, project: Any = None, path: Path | None = None, **who: str) -> dict[str, Any]:
        from kernel.insight_import import feeds

        return feeds.add(self.factory, (project or self.shop).pid, {"kind": "folder", "label": "Notes",
                                                                     "path": str(path or self.notes)}, **(who or DEV))

    def machine(self, name: str = "build-server", system: str = "linux") -> dict[str, Any]:
        from kernel import machines

        return machines.add(self.factory, {"name": name, "reach": "ssh", "address": f"dev@{name}.example.com",
                                           "os": system}, **IT)["machine"]
