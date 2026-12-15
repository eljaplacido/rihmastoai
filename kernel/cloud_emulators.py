"""Local multi-cloud emulators (`floci.io` style) across AWS, Azure, and Google Cloud (FR-FLC1).

Provides loopback-only local emulation containers so builders can run integration tests, gate suites,
and live Console previews against cloud storage, queues, secrets, and endpoints before cloud credentials
or accounts exist:

- AWS (`aws`): `127.0.0.1:4566` (`AWS_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID=test`, `AWS_SECRET_ACCESS_KEY=test`)
- Azure (`azure`): `127.0.0.1:4577` (`AZURE_EMULATOR_ENDPOINT`, `AZURE_STORAGE_ENDPOINT`, `AZURE_KEYVAULT_ENDPOINT`,
  `COSMOS_EMULATOR_ENDPOINT`)
- GCP (`gcp`): `127.0.0.1:4588` (`GCP_EMULATOR_ENDPOINT`, `STORAGE_EMULATOR_HOST`, `PUBSUB_EMULATOR_HOST`,
  `FIRESTORE_EMULATOR_HOST`)

All ports bind exclusively to `127.0.0.1`. Real cloud tokens are never stored or injected here; when Docker
is absent or the daemon is stopped, `status()` and `start()` report what is missing cleanly without claiming
emulation is active.
"""

from __future__ import annotations

import os
import socket
import urllib.parse
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from kernel.roads import DockerCLI, RoadError

PROVIDERS = ("aws", "azure", "gcp")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
ENV_MODE = "RIHMA_CLOUD_EMULATORS"

_INTEGRATION_PROVIDER = {
    "s3": "aws",
    "azure_blob": "azure",
    "gcs": "gcp",
    "bigquery": "gcp",
    "gdrive": "gcp",
}
_ROAD_PROVIDER = {
    "aws-ecs": "aws",
    "azure-containerapps": "azure",
    "gcp-cloudrun": "gcp",
}


class EmulatorRefused(ValueError):
    """Raised when an emulator request is invalid or Docker cannot perform it."""


@dataclass(frozen=True)
class EmulatorSpec:
    """Declarative specification for one local loopback cloud emulator."""

    provider: str
    title: str
    default_image: str
    image_env: str
    port: int
    container_port: int
    container_name: str
    host: str = "127.0.0.1"

    def image(self, environ: Mapping[str, str] | None = None) -> str:
        env = environ if environ is not None else os.environ
        override = str(env.get(self.image_env) or "").strip()
        return override or self.default_image

    def url(self) -> str:
        return f"http://{self.host}:{self.port}"


SPECS: dict[str, EmulatorSpec] = {
    "aws": EmulatorSpec(
        provider="aws",
        title="AWS local emulator (Floci)",
        default_image="floci/floci:latest",
        image_env="RIHMA_FLOCI_AWS_IMAGE",
        port=4566,
        container_port=4566,
        container_name="rihmasto-floci-aws",
    ),
    "azure": EmulatorSpec(
        provider="azure",
        title="Azure local emulator (Floci-Az)",
        default_image="floci/floci-az:latest",
        image_env="RIHMA_FLOCI_AZURE_IMAGE",
        port=4577,
        container_port=4577,
        container_name="rihmasto-floci-azure",
    ),
    "gcp": EmulatorSpec(
        provider="gcp",
        title="Google Cloud local emulator (Floci-GCP)",
        default_image="floci/floci-gcp:latest",
        image_env="RIHMA_FLOCI_GCP_IMAGE",
        port=4588,
        container_port=4588,
        container_name="rihmasto-floci-gcp",
    ),
}


def sdk_env(provider: str, *, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """Standard SDK endpoint environment overrides for a single emulated cloud provider."""
    spec = spec_of(provider)
    url = spec.url()
    env = environ if environ is not None else os.environ
    if provider == "aws":
        return {
            "AWS_ENDPOINT_URL": url,
            "AWS_ENDPOINT_URL_S3": url,
            "AWS_ACCESS_KEY_ID": "test",
            "AWS_SECRET_ACCESS_KEY": "test",
            "AWS_DEFAULT_REGION": str(env.get("AWS_DEFAULT_REGION") or "us-east-1"),
            "AWS_EC2_METADATA_DISABLED": "true",
        }
    if provider == "azure":
        conn = (
            "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
            f"BlobEndpoint={url}/devstoreaccount1;"
            f"QueueEndpoint={url}/devstoreaccount1;"
            f"TableEndpoint={url}/devstoreaccount1"
        )
        return {
            "AZURE_EMULATOR_ENDPOINT": url,
            "AZURE_STORAGE_ENDPOINT": url,
            "AZURE_KEYVAULT_ENDPOINT": url,
            "COSMOS_EMULATOR_ENDPOINT": url,
            "AZURE_STORAGE_CONNECTION_STRING": conn,
        }
    return {
        "GCP_EMULATOR_ENDPOINT": url,
        "STORAGE_EMULATOR_HOST": url,
        "PUBSUB_EMULATOR_HOST": url,
        "FIRESTORE_EMULATOR_HOST": url,
        "CLOUDSDK_API_ENDPOINT_OVERRIDES_STORAGE": f"{url}/",
    }


def spec_of(provider: str) -> EmulatorSpec:
    """Return the validated specification for ``provider`` or raise ``EmulatorRefused``."""
    key = str(provider or "").strip().lower()
    if key not in SPECS:
        raise EmulatorRefused(f"unknown cloud emulator provider {provider!r}; expected one of {', '.join(PROVIDERS)}")
    spec = SPECS[key]
    if spec.host not in LOOPBACK:
        raise EmulatorRefused(f"emulator {key} must bind to loopback only, got {spec.host!r}")
    return spec


def normalize_providers(providers: Iterable[str] | str | None) -> list[str]:
    """Expand ``None`` or ``'all'`` to every provider and validate names preserving order."""
    if providers is None:
        return list(PROVIDERS)
    raw = [providers] if isinstance(providers, str) else list(providers)
    items = [part.strip().lower() for item in raw for part in str(item).split(",") if part.strip()]
    if not items or "all" in items:
        return list(PROVIDERS)
    out: list[str] = []
    for item in items:
        spec = spec_of(item)
        if spec.provider not in out:
            out.append(spec.provider)
    return out


def _collect_mapped(records: Iterable[Any], mapping: dict[str, str], seen: list[str]) -> None:
    for item in records:
        if isinstance(item, dict):
            mapped = mapping.get(str(item.get("kind") or "").lower())
            if mapped and mapped not in seen:
                seen.append(mapped)


def infer_providers(project: Any = None, *, integrations: list[dict[str, Any]] | None = None,
                    roads: dict[str, Any] | None = None) -> list[str]:
    """Infer cloud emulator providers from a project's spec integrations and paved roads."""
    decls = list(integrations or (project.read("spec.json") or {}).get("integrations") or []) if project else list(integrations or [])
    out: list[str] = []
    _collect_mapped(decls, _INTEGRATION_PROVIDER, out)
    road_cfgs = roads
    if project is not None and road_cfgs is None:
        from kernel.roads import PavedRoads

        road_cfgs = PavedRoads.load(project.factory).roads
    _collect_mapped((road_cfgs or {}).values(), _ROAD_PROVIDER, out)
    return out


def _listening(url: str, timeout: float = 0.2) -> bool:
    """Check whether a loopback TCP socket accepts connections at ``url``."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or "127.0.0.1"
    if host not in LOOPBACK:
        return False
    try:
        with socket.create_connection((host, parts.port or 80), timeout=timeout):
            return True
    except OSError:
        return False


def _container_state(docker: DockerCLI, container: str) -> str | None:
    """Inspect container status via ``docker inspect``; returns state string or None if absent/unreadable."""
    if not docker.available():
        return None
    try:
        out = docker("inspect", "--format", "{{.State.Status}}", container, timeout=15)
        return out.strip() or None
    except (RoadError, OSError):
        return None


def _one_status(spec: EmulatorSpec, docker: DockerCLI, probe: Callable[[str], bool],
                environ: Mapping[str, str]) -> dict[str, Any]:
    listening = bool(probe(spec.url()))
    cstate = _container_state(docker, spec.container_name)
    running = listening or cstate == "running"
    return {
        "provider": spec.provider,
        "title": spec.title,
        "image": spec.image(environ),
        "host": spec.host,
        "port": spec.port,
        "url": spec.url(),
        "container": spec.container_name,
        "container_state": cstate,
        "listening": listening,
        "running": running,
        "env_keys": sorted(sdk_env(spec.provider, environ=environ).keys()),
    }


def status(providers: Iterable[str] | str | None = None, *, docker: DockerCLI | None = None,
           probe: Callable[[str], bool] | None = None,
           environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Read-only status for AWS, Azure, and GCP local loopback emulators."""
    cli = docker or DockerCLI()
    check_listen = probe or _listening
    env = environ if environ is not None else os.environ
    chosen = normalize_providers(providers)
    rows = {p: _one_status(SPECS[p], cli, check_listen, env) for p in chosen}
    return {
        "docker_available": cli.available(),
        "mode": str(env.get(ENV_MODE) or "auto"),
        "providers": rows,
        "active": [p for p in chosen if rows[p]["running"]],
    }


def _docker_daemon_ready(docker: DockerCLI) -> None:
    if not docker.available():
        raise EmulatorRefused("docker CLI is not installed on PATH; install Docker to start Floci emulators")
    try:
        docker("info", "--format", "{{.ServerVersion}}", timeout=15)
    except (RoadError, OSError) as exc:
        raise EmulatorRefused(f"docker daemon is not reachable: {exc}") from None


def start(providers: Iterable[str] | str | None = None, *, docker: DockerCLI | None = None,
          probe: Callable[[str], bool] | None = None,
          environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Start one or more Floci loopback containers if not already running."""
    cli = docker or DockerCLI()
    check_listen = probe or _listening
    env = environ if environ is not None else os.environ
    chosen = normalize_providers(providers)
    _docker_daemon_ready(cli)
    started: list[str] = []
    already: list[str] = []
    for p in chosen:
        spec = SPECS[p]
        if check_listen(spec.url()) or _container_state(cli, spec.container_name) == "running":
            already.append(p)
            continue
        cli("rm", "-f", spec.container_name, check=False, timeout=15)
        try:
            cli(
                "run", "--detach", "--name", spec.container_name,
                "--publish", f"{spec.host}:{spec.port}:{spec.container_port}",
                "--label", "rihmasto.emulator=floci",
                "--label", f"rihmasto.provider={spec.provider}",
                spec.image(env),
                timeout=120,
            )
        except RoadError as exc:
            raise EmulatorRefused(
                f"could not start {spec.provider} emulator ({spec.image(env)}): {exc}"
            ) from None
        started.append(p)
    snap = status(chosen, docker=cli, probe=check_listen, environ=env)
    return snap | {"started": started, "already_running": already}


def stop(providers: Iterable[str] | str | None = None, *, docker: DockerCLI | None = None,
         probe: Callable[[str], bool] | None = None,
         environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Stop and remove managed Floci loopback containers cleanly."""
    cli = docker or DockerCLI()
    check_listen = probe or _listening
    env = environ if environ is not None else os.environ
    chosen = normalize_providers(providers)
    stopped: list[str] = []
    if cli.available():
        for p in chosen:
            spec = SPECS[p]
            if _container_state(cli, spec.container_name) is not None:
                cli("rm", "-f", spec.container_name, check=False, timeout=30)
                stopped.append(p)
    return status(chosen, docker=cli, probe=check_listen, environ=env) | {"stopped": stopped}


def env_for(providers: Iterable[str] | str | None = None, *, project: Any = None,
            running_only: bool = True, probe: Callable[[str], bool] | None = None,
            environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return SDK endpoint overrides for running (or forced) local cloud emulators.

    Honors ``RIHMA_CLOUD_EMULATORS``:
    - ``off`` / ``none`` / ``0``: returns ``{}``;
    - ``force``: injects env even without an active loopback listener;
    - comma-separated provider list (e.g. ``aws,gcp``): filters to those providers.
    """
    env = environ if environ is not None else os.environ
    mode = str(env.get(ENV_MODE) or "auto").strip().lower()
    if mode in ("off", "none", "0", "false"):
        return {}
    force = mode == "force"
    if providers is not None:
        chosen = normalize_providers(providers)
    elif mode not in ("auto", "force", "all"):
        chosen = normalize_providers(mode)
    elif project is not None:
        chosen = infer_providers(project) or list(PROVIDERS)
    else:
        chosen = list(PROVIDERS)
    check_listen = probe or _listening
    out: dict[str, str] = {}
    for p in chosen:
        spec = SPECS[p]
        if not running_only or force or check_listen(spec.url()):
            out.update(sdk_env(p, environ=env))
    return out


__all__ = [
    "ENV_MODE",
    "EmulatorRefused",
    "EmulatorSpec",
    "LOOPBACK",
    "PROVIDERS",
    "SPECS",
    "env_for",
    "infer_providers",
    "normalize_providers",
    "sdk_env",
    "spec_of",
    "start",
    "status",
    "stop",
]
