"""CLI subcommands for local multi-cloud emulators (`rihmasto emulators status|start|stop|env`)."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel import cloud_emulators as emu

Args = argparse.Namespace


def add_parsers(sub: Any) -> None:
    """Register ``rihmasto emulators`` commands onto the CLI subparser."""
    root = sub.add_parser(
        "emulators",
        help="local loopback cloud emulators across AWS, Azure, and GCP (floci.io style, FR-FLC1)",
    ).add_subparsers(dest="sub", required=True)
    for name, help_text in (
        ("status", "show Docker readiness, loopback ports, and running cloud emulators"),
        ("start", "start loopback Floci containers (requires local Docker daemon)"),
        ("stop", "stop managed loopback Floci containers"),
        ("env", "print SDK endpoint environment overrides for running or selected providers"),
    ):
        p = root.add_parser(name, help=help_text)
        p.add_argument(
            "--provider",
            action="append",
            default=None,
            help="provider name (aws, azure, gcp) or all; repeatable",
        )
        if name == "env":
            p.add_argument("--all", action="store_true", help="print SDK env even when listeners are not yet running")
            p.add_argument("--project", default=None, help="infer providers from project integrations and roads")


def handlers(show: Callable[[Any], None]) -> dict[str, Callable[[Any, Args], int | None]]:
    """Return CLI handler mappings for ``emulators`` subcommands."""
    def _status(_f: Any, a: Args) -> None:
        show(emu.status(a.provider))

    def _start(_f: Any, a: Args) -> None:
        show(emu.start(a.provider))

    def _stop(_f: Any, a: Args) -> None:
        show(emu.stop(a.provider))

    def _env(f: Any, a: Args) -> None:
        project = f.project(a.project) if a.project else None
        out = emu.env_for(a.provider, project=project, running_only=not a.all)
        show({"env": out, "providers": sorted({k.split("_", 1)[0].lower() for k in out})})

    return {
        "emulators status": _status,
        "emulators start": _start,
        "emulators stop": _stop,
        "emulators env": _env,
    }


__all__ = ["add_parsers", "handlers"]
