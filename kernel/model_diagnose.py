"""Why a model endpoint's Test failed, and the fix, by rule (FR-MDL1-AC-11).

Models setup's Test (kernel/models_setup.py ``probe_role``) sends a role's endpoint a tiny prompt. When it fails, the
probe keeps a raw error ("HTTP 404: ...", "could not reach 127.0.0.1: ...", "the answer is not an OpenAI-compatible
reply ..."). ``diagnose`` reads that error, never a model, and says the cause in words, the steps that fix it, and when
the fix is a different address or model name, the corrected value to apply:

- ``key_missing`` / ``key_in_gnomon``: the key's variable is not set here, or Gnomon holds it and Test cannot send it;
- ``unauthorized`` (401/403) and ``blocked_user_agent`` (403 with Cloudflare's 1010: the client was refused);
- ``wrong_path`` (404 at an address without its version segment, or with /chat/completions twice): the corrected
  base URL is proposed;
- ``model_not_found`` (404/400 naming the model): the endpoint's own list (GET <base>/models, once, with the Test's
  headers) is read and the closest name proposed;
- ``rate_limited`` (429), ``provider_down`` (5xx, or a remote host that refused the connection): wait and test again;
- ``local_not_running`` (a refused connection on this machine): the server is not started, with the usual start for
  common local ports; ``host_unknown`` (the name does not resolve); ``timeout`` (a cold start: test again);
- ``not_openai`` (an HTML page or other non-JSON answer): the address is a web page, the API's base is proposed;
- ``unknown``: the raw error is kept and said.

A key never appears in what is said, the steps or the proposal: every text is scrubbed of it. Nothing is written.
"""

from __future__ import annotations

import difflib
import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit, urlunsplit

CHAT_PATH = "/chat/completions"
LIST_TIMEOUT = 8
_HTTP = re.compile(r"^HTTP (\d{3}):\s*(.*)$", re.S)
_VERSION_SEG = re.compile(r"/v\d+(?:beta\d*|alpha\d*)?(?:/|$)")
_REFUSED = re.compile(r"refused|10061|errno 111|econnrefused", re.I)
_DNS = re.compile(r"getaddrinfo|name or service not known|nodename nor servname|no address associated|"
                  r"errno -[23]\b|11001|temporary failure in name resolution|name resolution", re.I)
_TIMEOUT = re.compile(r"timed out|timeout", re.I)
_MODEL_WORDS = re.compile(r"model_not_found|model[^.]{0,60}(?:not found|does not exist|not exist|unknown|"
                          r"invalid|not available|no such)|(?:unknown|invalid|no such) model", re.I)
_CLOUDFLARE = re.compile(r"\b1010\b|cloudflare", re.I)
_HTML = re.compile(r"<\s*(?:!doctype|html|head|body)\b", re.I)
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "0.0.0.0")
# The usual server behind a common local port, and how it is started (generic: the person's own may differ).
LOCAL_STARTS = {11434: "Ollama: run `ollama serve` (or open the Ollama app)",
                8080: "llama.cpp: run `llama-server -m <your model file> --port 8080`",
                1234: "LM Studio: open it and start its local server",
                8000: "vLLM: run `vllm serve <your model> --port 8000`"}
Lister = Callable[[str], list[str] | None]


def scrub(text: Any, secret: str | None) -> str:
    """One line of ``text`` with the key replaced, never the key itself."""
    out = " ".join(str(text or "").split())[:300]
    return out.replace(secret, "[key]") if secret else out


def base_of(url: str) -> str:
    """The base URL a person types (".../v1") for the chat URL the routing keeps."""
    url = str(url or "").rstrip("/")
    while url.endswith(CHAT_PATH):
        url = url[: -len(CHAT_PATH)].rstrip("/")
    return url


def _wrong_path(url: str) -> str | None:
    """The corrected base URL when the address lacks its version segment or repeats the chat path; else None."""
    parts = urlsplit(str(url or ""))
    if not parts.hostname:
        return None
    base = base_of(url)
    path = urlsplit(base).path.rstrip("/")
    if parts.path.count(CHAT_PATH) > 1 or CHAT_PATH in path:
        clean = path.split(CHAT_PATH)[0].rstrip("/")
        return urlunsplit((parts.scheme, parts.netloc, clean, "", ""))
    if not _VERSION_SEG.search(path + "/"):
        return urlunsplit((parts.scheme, parts.netloc, path + "/v1", "", ""))
    return None


def _out(cause: str, said: str, fix: list[str], proposal: dict[str, str] | None = None,
         retry: bool = False) -> dict[str, Any]:
    return {"cause": cause, "said": said, "fix": fix, "proposal": proposal or None, "retry": retry}


def _local_start(url: str) -> str:
    port = urlsplit(url).port
    known = LOCAL_STARTS.get(port or 0)
    return known or "start the model server on this machine (the program that serves this address and port)"


def _closest(model: str, names: list[str]) -> str | None:
    if not names:
        return None
    hit = difflib.get_close_matches(model, names, n=1, cutoff=0.3)
    if hit:
        return hit[0]
    low = model.lower().split("/")[-1].split(":")[0]
    return next((n for n in names if low and low in n.lower()), None)


def _model_not_found(where: dict[str, Any], lister: Lister | None, said_raw: str) -> dict[str, Any]:
    model, base = str(where.get("model") or ""), base_of(where.get("url") or "")
    names = lister(base) if lister and base else None
    if names is None:
        return _out("model_not_found", f"The endpoint does not know the model {model!r} ({said_raw}).",
                    [f"List the models it offers ({base}/models, or Find models in Models setup) and set one of "
                     "them as the role's model.", "Then press Test again."])
    best = _closest(model, names)
    shown = ", ".join(names[:8]) + (" ..." if len(names) > 8 else "")
    if best is None:
        return _out("model_not_found", f"The endpoint does not know the model {model!r}; it offers: {shown}.",
                    ["Set one of its models as the role's model, then press Test again."])
    return _out("model_not_found", f"The endpoint does not know the model {model!r}; the closest it offers is "
                f"{best!r} (it lists: {shown}).", [f"Set the model to {best}, then press Test again."],
                {"model": best})


def _http(code: int, body: str, where: dict[str, Any], lister: Lister | None) -> dict[str, Any]:
    url, raw = str(where.get("url") or ""), body[:160]
    if code in (401, 403):
        if code == 403 and _CLOUDFLARE.search(body):
            return _out("blocked_user_agent", "The provider's firewall refused the request itself (403, error 1010): "
                        "it blocks the client, not the key.", ["Gnomon sends the header the provider accepts, so a "
                        "real run may work: press Test again once, and if it still fails ask the provider to allow "
                        "API clients.", "Or point the role at another route to the same model."], retry=True)
        return _out("unauthorized", f"The endpoint refused the key ({code}): it is wrong, expired or for another "
                    f"provider ({raw}).", ["Check the key's variable holds this provider's key (Change › The API "
                    "key), or store the key again.", "Then press Test again."])
    if code in (404, 400) and _MODEL_WORDS.search(body):
        return _model_not_found(where, lister, raw)
    if code == 404:
        fixed = _wrong_path(url)
        if fixed:
            return _out("wrong_path", f"Nothing answers at {base_of(url)}{CHAT_PATH} (404): the base URL should "
                        f"be {fixed}.", [f"Set the base URL to {fixed}, then press Test again."], {"base_url": fixed})
        return _out("wrong_path", f"Nothing answers at {url} (404): the base URL is not this provider's "
                    "OpenAI-compatible API.", ["Check the provider's documentation for its OpenAI-compatible base URL "
                    "(it usually ends in /v1), set it, then press Test again."])
    if code == 429:
        return _out("rate_limited", f"The provider says too many requests (429): {raw}.",
                    ["Wait a minute and press Test again.", "If it keeps happening, check the plan's limits or "
                     "credit with the provider."], retry=True)
    if code >= 500:
        return _out("provider_down", f"The provider failed on its side ({code}).",
                    ["Press Test again in a few minutes.", "If it stays down, point the role at its fallback or "
                     "another provider."], retry=True)
    return _out("unknown", f"The endpoint answered {code}: {raw}.", ["Read the provider's message above; press Test "
                "again after changing what it names."])


def _unreached(error: str, where: dict[str, Any]) -> dict[str, Any]:
    url = str(where.get("url") or "")
    host = urlsplit(url).hostname or "the host"
    if _DNS.search(error):
        return _out("host_unknown", f"The name {host} does not resolve from this machine.",
                    [f"Check the host name in the base URL ({base_of(url)}): a typo, or a VPN or tailnet that is "
                     "not connected.", "Then press Test again."])
    if _TIMEOUT.search(error):
        return _out("timeout", f"{host} did not answer in time: a model that is loading (a cold start) or a busy "
                    "server.", ["Press Test again: a model loaded once answers faster."], retry=True)
    if _REFUSED.search(error) and (host in LOCAL_HOSTS or where.get("local")):
        return _out("local_not_running", f"Nothing listens at {host}:{urlsplit(url).port or ''} on this machine: "
                    "the model server is not started.", [f"Start it. {_local_start(url)}.", "Then press Test again."],
                    retry=True)
    if _REFUSED.search(error):
        return _out("provider_down", f"{host} refused the connection: the service is down or the port is wrong.",
                    ["Check the port in the base URL, then press Test again in a few minutes."], retry=True)
    return _out("unknown", f"{host} could not be reached: {error[:160]}.", ["Check the base URL and this machine's "
                "network, then press Test again."])


def diagnose(probe: dict[str, Any], where: dict[str, Any], body: str | None = None, *,
             lister: Lister | None = None, secret: str | None = None) -> dict[str, Any] | None:
    """The cause of a failed Test, what to do and the corrected value to apply; None for a Test that answered.
    ``where``: the endpoint's ``url``, ``model`` and whether it is ``local``. ``lister`` reads the endpoint's own
    model list for an unknown model. Every text is scrubbed of ``secret``."""
    if probe.get("ok"):
        return None
    error = str(body if body is not None else probe.get("error") or "")
    if "is not set: set" in error or "its key is not set" in error:
        got = _out("key_missing", "Its key is not set here, so Test cannot send it.", [
            "Set the variable the role names, or store a key in Models setup (Change › The API key).",
            "Then press Test again."])
    elif "which Rihmasto never reads" in error:
        got = _out("key_in_gnomon", "Gnomon holds its key, and Rihmasto never reads Gnomon's keys, so Test cannot "
                   "send it; a real run goes through Gnomon and uses it.", [
                       "To test here too, set the variable or store the key in Models setup.",
                       "Or trust the run: the first real run says whether it answers."])
    elif (m := _HTTP.match(error)) is not None:
        got = _http(int(m.group(1)), m.group(2), where, lister)
    elif error.startswith("could not reach"):
        got = _unreached(error, where)
    elif "not an OpenAI-compatible reply" in error:
        fixed = _wrong_path(str(where.get("url") or ""))
        got = _out("not_openai", "The address answers, but with a web page or other text, not an OpenAI-compatible "
                   "reply: it is not the API's base URL.", [f"Set the base URL to {fixed}, then press Test again."
                                                            if fixed else "Set the provider's OpenAI-compatible base "
                                                            "URL (it usually ends in /v1), then press Test again."],
                   {"base_url": fixed} if fixed else None)
    else:
        got = _out("unknown", f"The Test failed: {error[:200]}.", ["Read the error, change what it names in Models "
                   "setup, then press Test again."])
    return _clean(got, secret)


def _clean(got: dict[str, Any], secret: str | None) -> dict[str, Any]:
    got["said"] = scrub(got["said"], secret)
    got["fix"] = [scrub(s, secret) for s in got["fix"]]
    if got["proposal"]:
        got["proposal"] = {k: scrub(v, secret) for k, v in got["proposal"].items()}
    return got


def list_models(base: str, headers: dict[str, str], opener: Any, timeout: float = LIST_TIMEOUT) -> list[str] | None:
    """The model ids GET <base>/models lists (OpenAI's shape), once; None when it cannot be read."""
    request = urllib.request.Request(base.rstrip("/") + "/models", headers=headers, method="GET")
    try:
        with opener.open(request, timeout=timeout) as res:
            data = json.loads(res.read(262144).decode("utf-8", errors="replace"))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    rows = data.get("data") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return None
    return [str(r.get("id")) for r in rows if isinstance(r, dict) and r.get("id")][:200]


def for_role(role: str, probe: dict[str, Any], *, environ: dict[str, str] | None = None,
             listing: bool = True) -> dict[str, Any] | None:
    """``diagnose`` for one role's failed Test, with the role's endpoint read from the routing and its model list read
    with the same headers and opener as the Test (``listing``). Never raises: a diagnosis that cannot be made is
    ``unknown`` with the raw error."""
    from kernel import models_setup as ms

    try:
        routing = ms._role_routing(role)
        spec = routing["roles"][role]
        ep = routing.get("endpoints", {}).get(spec["endpoint"]) or {}
        url, (_, key) = str(ep.get("url") or ""), ms._key_of(ep, environ)
        where = {"url": url, "model": spec["model"], "local": ms.is_local(url, ep)}
        headers = {"User-Agent": "rihmasto-models-test", **({"Authorization": f"Bearer {key}"} if key else {})}
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if where["local"] \
            else urllib.request.build_opener()
        lister = (lambda base: list_models(base, headers, opener)) if listing and url else None
        return diagnose(probe, where, lister=lister, secret=key)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"cause": "unknown", "said": f"The Test failed: {scrub(probe.get('error'), None)} ({type(exc).__name__} "
                "while reading the cause).", "fix": ["Press Test again; change what the error names."],
                "proposal": None, "retry": False}


__all__ = ["base_of", "diagnose", "for_role", "list_models", "scrub"]
