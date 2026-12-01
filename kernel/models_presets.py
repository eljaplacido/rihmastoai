"""Model presets in one click (FR-STA1, FB-0021): find an endpoint's models and use a preset for every role.

The owner (2026-11-30): "reconfiguring models should be way easier". Setting five roles one form at a time, knowing
each URL and the exact model ids, is replaced by:

- ``list_models(preset)``: the endpoint's own list of models (``GET {base}/models``), with the key found as Test
  finds it (an environment variable, or a key stored outside the repository) and sent only to that preset's host,
  never echoed: a refused key says "the key was refused", a host that does not answer says "not reachable";
- ``apply(preset)``: every role (or those named) pointed at the preset's endpoint in one signed change, the
  builder and the analyst on its main model and the verifier and the hidden-test writer on a model of **another
  family** (the verifier must never be the builder's family): the preset's own second model, else the first of
  the endpoint's list from another family, else the verifier keeps what it has and the answer says so. The change
  is checked as a whole before it is kept (kernel/models_setup.py ``_keep``), so it never leaves a half-set routing;
  the factory's ledger records the preset, the host and the models per role (``models_preset_applied``), never a
  key.

The network GPU machine preset reads its address from the machines list (a machine named or aliased ``gpu``, or the
machine the person named), else it uses the name ``gpu`` for the person's own network to resolve.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from kernel import lanes
from kernel import models_setup as ms

LIST_TIMEOUT = 8
FIRST_FAMILY = ("analyst", "builder")
OTHER_FAMILY = ("verifier", "holdout_author")
SHOWN_MODELS = 200


def preset(pid: str, factory: Any = None) -> dict[str, Any]:
    """A preset by id, its address made concrete (a network GPU machine's from the machines list)."""
    found = next((dict(p) for p in ms.PRESETS if p["id"] == pid), None)
    if found is None:
        raise ms.ModelsRefused(f"no preset {pid!r}; the presets are {', '.join(p['id'] for p in ms.PRESETS)}")
    if pid == "gpu_machine" and factory is not None:
        host = gpu_host(factory)
        if host:
            found["base_url"] = f"http://{host}:8080/v1"
            found["from_machine"] = True
    return found


def gpu_host(factory: Any, name: str = "gpu") -> str | None:
    """The address of the machine named or aliased ``name`` (``gpu`` by default) in the machines list, or None."""
    from kernel import machines

    for m in machines.listed(factory):
        names = [m.get("name") or "", *(m.get("aliases") or [])]
        if any(str(n).lower() == name.lower() for n in names):
            addr = str(m.get("address") or "").strip()
            host = urlsplit(addr).hostname if "://" in addr else addr.rsplit("@", 1)[-1].split(":")[0]
            return host or str(m["name"])
    return None


def _key(p: dict[str, Any]) -> str | None:
    name = p.get("key_env")
    if not name:
        return None
    return os.environ.get(name) or ms.stored_keys().get(name)


def _opener(url: str) -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({})) if ms.is_local(url) \
        else urllib.request.build_opener()


def list_models(pid: str, factory: Any = None, *, base_url: str | None = None,
                timeout: float = LIST_TIMEOUT) -> dict[str, Any]:
    """The models the preset's endpoint offers, or why it cannot say. Records nothing; the key is never shown."""
    p = preset(pid, factory)
    base = (base_url or p["base_url"]).rstrip("/")
    out: dict[str, Any] = {"preset": pid, "label": p["label"], "host": urlsplit(base).hostname, "ok": False,
                           "models": []}
    key = _key(p)
    if p.get("key_env") and not key:
        return out | {"error": f"its key is not set here: set {p['key_env']} or store a key in Models setup, then "
                               "Find models again"}
    headers = {"User-Agent": "rihmasto-models-list", "Accept": "application/json",
               "x-opencode-session": f"rihmasto-list-{os.getpid()}-{int(time.time())}",
               **({"Authorization": f"Bearer {key}"} if key else {})}
    try:
        with _opener(base).open(urllib.request.Request(base + "/models", headers=headers), timeout=timeout) as res:
            data = json.loads(res.read(2 * 1024 * 1024).decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        exc.close()
        why = "the key was refused" if exc.code in (401, 403) else f"it answered HTTP {exc.code}"
        return out | {"error": why}
    except (urllib.error.URLError, OSError):
        return out | {"error": f"{out['host']} is not reachable from this machine"}
    except ValueError:
        return out | {"error": "its answer is not a list of models"}
    rows = data.get("data") if isinstance(data, dict) else data
    ids = [str(r.get("id")) for r in rows or [] if isinstance(r, dict) and r.get("id")] if isinstance(rows, list) \
        else []
    return out | {"ok": True, "models": sorted(set(ids))[:SHOWN_MODELS], "count": len(set(ids))}


def _family(routing: dict[str, Any], model: str) -> str:
    return str(((routing.get("models") or {}).get(model) or {}).get("family") or ms.family_of(model))


def _offered(model: str | None, listed: list[str]) -> str | None:
    """The preset's own model when the endpoint offers it (or when its list is not known)."""
    return model if model and (not listed or model in listed) else None


def choose(p: dict[str, Any], listed: list[str], routing: dict[str, Any],
           models: dict[str, str] | None = None) -> tuple[str, str | None]:
    """The preset's main model and a model of another family for the verifier (None when there is none)."""
    models = models or {}
    main = models.get("builder") or _offered(p.get("model"), listed) or (listed[0] if listed else "")
    if not main:
        raise ms.ModelsRefused(f"{p['label']} names no model: Find models first, or name the model")
    fam = _family(routing, main)
    other = models.get("verifier") or _offered(p.get("other"), listed) or next(
        (m for m in listed if _family(routing, m) != fam), None)
    if other and _family(routing, other) == fam:
        raise ms.ModelsRefused(f"the verifier must be another model family than the builder ({fam})")
    return main, other


def _roles(roles: Any, routing: dict[str, Any]) -> list[str]:
    known = list((routing.get("roles") or {}).keys())
    if roles in (None, "", "all"):
        return known
    wanted = [r for r in (roles if isinstance(roles, list) else re.split(r"[,\s]+", str(roles))) if r]
    bad = [r for r in wanted if r not in known]
    if bad:
        raise ms.ModelsRefused(f"no role {', '.join(bad)}; the roles are {', '.join(known)}")
    return wanted


def plan(pid: str, factory: Any = None, *, roles: Any = "all", models: dict[str, str] | None = None,
         listed: list[str] | None = None) -> dict[str, Any]:
    """What applying the preset would set, role by role, before anything is kept."""
    p = preset(pid, factory)
    routing = lanes.read_routing() or {}
    if listed is None:
        got = list_models(pid, factory) if not (models or {}).get("builder") and not p.get("model") else {}
        listed = got.get("models") or []
    main, other = choose(p, listed, routing, models)
    out: dict[str, str] = {}
    kept: list[str] = []
    for role in _roles(roles, routing):
        if role in OTHER_FAMILY:
            if other:
                out[role] = (models or {}).get(role) or other
            else:
                kept.append(role)
        else:
            out[role] = (models or {}).get(role) or main
    return {"preset": pid, "label": p["label"], "base_url": p["base_url"], "roles": out, "kept": kept,
            "private": bool(p.get("private")), "key_env": p.get("key_env") or None}


def apply(factory: Any, pid: str, *, person: str, persona: str, roles: Any = "all",
          models: dict[str, str] | None = None) -> dict[str, Any]:
    """Point every role (or those named) at the preset in one signed, checked change."""
    ms._signed(person, persona)
    planned = plan(pid, factory, roles=roles, models=models)
    if not planned["roles"]:
        raise ms.ModelsRefused("nothing to set: name a role")
    routing = lanes.read_routing() or {}
    overlay = ms._overlay()
    url = ms.chat_url(planned["base_url"])
    for role, model in planned["roles"].items():
        endpoint = ms._endpoint_for(routing, overlay, role, url, planned["key_env"], planned["private"])
        overlay.setdefault("roles", {})[role] = {"model": ms._model_name(model), "endpoint": endpoint}
        overlay.setdefault("models", {})[model] = {"family": _family(routing, model)}
    ms._keep(overlay)
    host = urlsplit(planned["base_url"]).hostname
    ms._ledger(factory, "models_preset_applied", {"preset": pid, "host": host, "roles": planned["roles"],
                                                  "kept": planned["kept"], "person": person, "persona": persona})
    return planned | {"host": host, "said": said(planned, host)}


def said(planned: dict[str, Any], host: str | None) -> str:
    roles = ", ".join(f"{r} {m}" for r, m in planned["roles"].items())
    kept = (f" The {', '.join(planned['kept'])} kept what they had: {planned['label']} offers no model of another "
            "family than the builder's." if planned["kept"] else "")
    return f"{planned['label']} at {host} now answers: {roles}.{kept} Test each role to see it answer."


__all__ = ["apply", "choose", "gpu_host", "list_models", "plan", "preset"]
