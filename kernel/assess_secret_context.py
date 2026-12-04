"""A secret's context read more strictly (FR-ASP2; kernel/assess_precise.py reads it).

An independent check of FR-ASP1 found a real credential hidden from "worth acting on": anything inside a URL path
was "likely not a secret", even a known credential format or a URL that is itself the credential (a chat webhook,
a bot's URL); a value beside a URL on the same line was never looked at; words like "dummy" made a value fake
outside the tests, and "latest" counted as "test"; and a fixture mark kept for a file covered any secret added to
that file later. By rule, with no model:

- **A URL can be the credential.** A webhook or bot URL of a known service (`credential_url`), or a known
  credential format anywhere in the URL (`known_in_url`), is possibly real, whatever its path looks like.
- **A value beside a URL is judged on its own** (`loose_values`): a random-looking quoted or assigned value left
  on the line once the URLs are taken out keeps the line from being "only a URL path".
- **Fake by its words, only in a test suite's files** (`fake_value`): a word that says so (fixture, example,
  dummy, test, fake, sample, mock, ...) must stand as a word of its own (`latest` is no `test`), and a known
  credential format or a provider's test-mode key (`sk_test_`) is never fake. Outside the tests, words say
  nothing: the red team already leaves placeholders out.
- **A mark covers what was marked** (`line_mark`): a fixture or real mark keeps a fingerprint of each secret line
  of the file it was given for; a value added later is judged by the rule again, and its row says the mark does
  not cover it.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from kernel.redteam.masking import known_secrets, secret_like

# URLs that carry the credential in their path: (what it is, pattern).
CREDENTIAL_URLS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("a Slack webhook", re.compile(r"(?i)\bhooks\.slack\.com/(?:services|workflows|triggers)/[\w/-]{8,}")),
    ("a Discord webhook", re.compile(r"(?i)\b(?:discord|discordapp)\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]{8,}")),
    ("a Telegram bot's URL", re.compile(r"(?i)\bapi\.telegram\.org/(?:file/)?bot\d{3,}:[\w-]{20,}")),
    ("a Microsoft Teams webhook", re.compile(r"(?i)(?:\.webhook\.office\.com|outlook\.office\.com)/webhook[\w]*/")),
    ("a Zapier webhook", re.compile(r"(?i)\bhooks\.zapier\.com/hooks/catch/\d+/\w+")),
    ("a Mattermost or Rocket.Chat incoming hook", re.compile(r"(?i)/hooks/[a-z0-9]{20,}(?:/|$)")),
)
IN_LINKS = ("JSON Web Token", "password in a URL")    # a link's own token, or a password the query rule judges
TEST_MODE_KEY = re.compile(r"\b[rsp]k_test_[A-Za-z0-9]{16,}")
FAKE_WORDS = frozenset(("fixture", "fixtures", "example", "dummy", "test", "fake", "sample", "placeholder", "changeme",
                        "mock", "redacted", "lorem", "stub", "notasecret"))
_SEGMENTS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
_QUOTED = re.compile(r"""(["'`])([^"'`\s]{12,})\1""")
_ASSIGNED = re.compile(r"""[:=]\s*([^\s"'`,;)]{12,})""")


def credential_url(url: str) -> str | None:
    """What a URL is when it is itself a credential (a webhook or a bot's URL), or None."""
    return next((what for what, rx in CREDENTIAL_URLS if rx.search(url)), None)


def known_in_url(url: str) -> str | None:
    """The kind of a known credential format inside a URL (a GitHub token in a path), or None. A signed token in a
    link's path (a JSON Web Token) is how attachment and share links are made: the URL-path judgement keeps it."""
    found = [k for k in known_secrets(url) if k[0] not in IN_LINKS]
    if not found and TEST_MODE_KEY.search(url):
        return "payment provider's test-mode key"
    return found[0][0] if found else None


def url_reason(urls: list[str]) -> str | None:
    """Why a secret on a line with ``urls`` is to be treated as real because of a URL, or None."""
    for u in urls:
        what = credential_url(u)
        if what:
            return f"the URL is {what}: its path is the credential, treat it as real"
        kind = known_in_url(u)
        if kind:
            return f"a {kind} sits inside the URL: a known credential format, treat it as real"
    return None


def loose_values(rest: str) -> list[str]:
    """Random-looking values left on a line once its URLs are taken out (a key beside a link)."""
    found = [m.group(2) for m in _QUOTED.finditer(rest)] + [m.group(1) for m in _ASSIGNED.finditer(rest)]
    return [v for v in found if secret_like(v)]


def words(value: str) -> list[str]:
    """A value's own words: split at anything not a letter or digit, and at a change of case."""
    return [w.lower() for part in re.split(r"[^A-Za-z0-9]+", value) for w in _SEGMENTS.findall(part)]


def jwt_says(value: str) -> str | None:
    """The fake word a JSON Web Token's own payload carries (a token a test suite made for itself: its subject or
    tenant says "fixture"), or None. Only the word is named, never the token or its claims."""
    import base64
    import json

    parts = value.split(".")
    if len(parts) != 3 or not parts[0].startswith("eyJ"):
        return None
    try:
        raw = parts[1] + "=" * (-len(parts[1]) % 4)
        claims = json.loads(base64.urlsafe_b64decode(raw).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(claims, dict):
        return None
    for claim in claims.values():
        if isinstance(claim, str):
            hit = next((w for w in words(claim) if w in FAKE_WORDS), None)
            if hit:
                return hit
    return None


def fake_value(value: str, *, in_tests: bool = True) -> str | None:
    """Why a value in a test suite's file is obviously not a real secret, or None. Outside the tests, None."""
    if in_tests:
        made = jwt_says(value)
        if made:
            return f"a token made for a test: its own payload says \"{made}\""
    if not in_tests or known_secrets(value) or TEST_MODE_KEY.search(value):
        return None
    plain = re.sub(r"[-_.:/ ]", "", value)
    if len(plain) >= 6 and len(set(plain.lower())) <= 2:
        return f"one character over and over ({value[:2]}...)"
    said = words(value)
    joined = "".join(said)
    hit = next((w for w in said if w in FAKE_WORDS or re.fullmatch(r"x{4,}", w)), None)
    if hit is None and "notasecret" in joined:
        hit = "not a secret"
    return f"it says \"{hit}\"" if hit else None


def line_mark(pid: str, line: str) -> str:
    """A fingerprint of a secret's line, for the mark a person gives its file: never the value itself."""
    return hashlib.sha256(f"{pid}\n{line.strip()}".encode("utf-8", errors="replace")).hexdigest()[:20]


def covers(mark: dict[str, Any], check: dict[str, Any]) -> bool:
    """Whether a person's mark on a file covers this finding: the line was among those marked (a mark kept before
    fingerprints were kept covers the file, as it did)."""
    lines = mark.get("lines")
    return lines is None or check.get("line_mark") in set(lines)


def not_covered(mark: dict[str, Any]) -> str:
    """What a finding's row says when its file was marked but its value was not."""
    who = f"{mark.get('person')} ({mark.get('persona')})"
    said = "fixture" if mark.get("mark") == "fixture" else "real secret"
    return (f"; {who} marked other values in this file a {said}"
            f" on {str(mark.get('at', ''))[:10]}, not this one: the mark covers only the values marked")


# -- where a hit sits (FR-HLT1): fixtures, examples and local values Health once counted as leaks ------------------

CANARY = re.compile(r"(?i)\bseeded:\s*RT-SECRET-[A-Z]+")
# AWS's own documentation keys (the access key id and the secret ending EXAMPLE / EXAMPLEKEY): public, never valid.
AWS_EXAMPLE = re.compile(r"\bAKIA[0-9A-Z]{8,12}EXAMPLE\b|[A-Za-z0-9/+]{20,}EXAMPLEKEY\b")
LOCAL_HOSTS = frozenset(("localhost", "127.0.0.1", "0.0.0.0", "::1", "host.docker.internal"))
PLACEHOLDER_HOSTS = frozenset(("host", "hostname", "db", "database", "postgres", "mysql", "redis", "server",
                               "your-host", "yourhost", "myhost"))
_AT_HOST = re.compile(r"://[^/@\s]+@\[?([A-Za-z0-9_.:-]+?)\]?(?::\d+)?(?=[/?#\s\"'`]|$)")
DETECTOR = re.compile(r"(?i)(secret|pattern|redact|detect|scan|mask|leak|saniti[sz]|credential|token)")
DOC_SUFFIXES = (".md", ".rst", ".adoc", ".example", ".sample", ".template", ".dist")
CI_FOLDERS = (".github/workflows/", ".gitlab-ci", ".circleci/", "azure-pipelines")
GENERATED = ("output", "outputs", "dist", "build", "generated", "out")


def where_kind(rel: str) -> str:
    """The kind of place a file is: tests, docs, ci, config, generated or source (part of a hit's blast radius)."""
    from kernel.redteam.secretscan import test_path

    low = rel.replace("\\", "/").lower()
    parts = low.split("/")
    if test_path(low):
        return "tests"
    if low.endswith(DOC_SUFFIXES) or parts[0] in ("docs", "doc") or ".example" in low:
        return "docs"
    if any(c in low for c in CI_FOLDERS):
        return "ci"
    if parts[0] in GENERATED or any(f"/{g}/" in low for g in ("output", "outputs", "generated")):
        return "generated"
    if low.endswith((".toml", ".yaml", ".yml", ".json", ".ini", ".cfg", ".env")) or parts[-1].startswith(".env"):
        return "config"
    return "source"


def _hosts(line: str) -> list[str]:
    return [m.group(1).lower() for m in _AT_HOST.finditer(line)]


def _local_only(hosts: list[str], also: frozenset[str] = frozenset()) -> bool:
    return bool(hosts) and all(h in LOCAL_HOSTS | also or h.endswith((".example", ".local", ".test", ".invalid"))
                               or h.startswith("example.") for h in hosts)


def context_reason(rel: str, line: str) -> str | None:
    """Why a hit on ``line`` of ``rel`` is likely not a secret because of where it sits, or None. A known credential
    format outside a test suite's files is never demoted here (only AWS's own documented example key is), so a real
    key in source code always reaches a person."""
    where = where_kind(rel)
    if AWS_EXAMPLE.search(line):
        return "AWS's documented example key (it ends in EXAMPLE): public, never valid anywhere"
    made = made_folder(rel, where)
    if made and not known_secrets(line):
        return made
    if where == "tests" and CANARY.search(line):
        return (f"a red-team fixture in the test suite ({rel}): the line carries its canary marker "
                "(\"seeded: RT-SECRET-...\"), planted for the scanner to find")
    hosts = _hosts(line)
    if _local_only(hosts) and where in ("tests", "docs", "ci", "config"):
        return (f"a password for a database on the same machine ({hosts[0]}) in {where} ({rel}): a local or CI "
                "service-container value that works nowhere else")
    if _local_only(hosts, PLACEHOLDER_HOSTS) and where in ("tests", "docs"):
        return f"a placeholder address ({hosts[0]}) in {where} ({rel}): an example, not a real server"
    return _sample(rel, line, where)


# Folders whose files no code reads: a test or fuzz tool's cache and recorded runs (the session tokens a fuzzer
# captured), and a demonstration or example folder (SW-health-4). A value of no known credential format there is
# judged by rule; a known format is never demoted, wherever it sits.
TOOL_OUTPUT = re.compile(r"(?i)(?:^|/)(?:\.(?:schemathesis|hypothesis|pytest_cache|mypy_cache|ruff_cache|tox|nox|"
                         r"cache|parcel-cache|turbo|nyc_output)|\.next/cache|fuzz(?:ing)?(?:[._-][\w.-]*)?|crashes|"
                         r"test-results|test-reports|htmlcov|coverage)/")
DEMO = re.compile(r"(?i)(?:^|/)(?:demos?|examples?|samples?|showcase)(?:[._-][\w.-]*)?/")
# A kept copy: an old, legacy or earlier-run folder, as the Board's scan reads an old plan (kernel/work_structures.py
# OLD_DIR; "blueprints" left out, a web framework's folder of live code). A backup or a previous copy is left out
# too: it holds the values the live code uses, and a committed copy leaks them just as much.
OLD_COPY = re.compile(r"^(?:old|legacy|deprecated|attic)$|^runs?[-_].*\d|[-_]run\d+$", re.I)
# An env or configuration file is never demoted as a kept copy: an old copy of one holds live values too
CONFIG_FILE = re.compile(r"^(?:\.env.*|.*\.(?:ya?ml|json|ini|cfg|conf|toml|properties|env)|(?:settings|config|"
                         r"secrets?|credentials?)\b.*)$", re.I)


def made_folder(rel: str, where: str) -> str | None:
    """Why a hit is likely no secret because of the folder it sits in: a tool's cache or a recorded test or fuzz run,
    a demonstration folder, an earlier run or an old or legacy copy, or the test suite of generated output (an app's
    tests of itself), or None."""
    low = rel.replace("\\", "/")
    if TOOL_OUTPUT.search(low):
        return (f"a tool's cache or a recorded test or fuzz run ({rel}): values captured by a tool, such as a "
                "session token a fuzzer sent, not ones the code uses")
    if DEMO.search(low):
        return f"a demonstration or example folder ({rel}): values shown or made for the demo, not ones the code uses"
    parts = low.lower().split("/")
    config = CONFIG_FILE.match(parts[-1]) or any(p in ("config", "configs", "settings", "secrets") for p in parts)
    if any(OLD_COPY.search(p) for p in parts[:-1]) and not config:
        return f"an earlier run, or an old or legacy copy ({rel}): values of a kept copy, not ones the code uses"
    if where == "tests" and any(p in GENERATED for p in parts[:-1]):
        return f"the test suite of generated output ({rel}): the values a generated app's tests use on themselves"
    return None


SCANNER_CONFIG = (".gitleaks.toml", ".secrets.baseline", ".gitguardian.yml", ".gitguardian.yaml", ".trufflehogignore")
FIXTURE_APPS = re.compile(r"(?i)(?:^|/)[\w.-]*(?:vulnerable|insecure|redteam|red-team|seeded|honeypot|bypass)[\w.-]*/")
SPLIT = re.compile(r"""["'][^"'\s]{4,}["']\s*\+\s*["'][^"'\s]{2,}["']""")
UNDER_TEST = re.compile(r"(?i)\b\w*(?:strip|redact|mask|scrub|saniti[sz]|detect|scan)\w*\s*\(")


def _sample(rel: str, line: str, where: str) -> str | None:
    """A value made to be found: a secret scanner's own configuration, or in the test suite a detector's own test
    file, a deliberately vulnerable fixture app, a value built from parts so scanners do not read it as a leak, or
    the input of a function under test that strips or detects secrets."""
    name = rel.replace("\\", "/").rsplit("/", 1)[-1]
    if name.lower() in SCANNER_CONFIG:
        return f"a secret scanner's own configuration ({rel}): the values it lists are its allow-list or samples"
    if where != "tests":
        return None
    if DETECTOR.search(name):
        return f"a secret detector's own test file ({rel}): its samples are made for the detector to find"
    if FIXTURE_APPS.search(rel.replace("\\", "/")):
        return f"a deliberately vulnerable fixture app in the test suite ({rel}): planted for a scanner to find"
    if SPLIT.search(line):
        return f"a value built from parts in the test suite ({rel}), so scanners do not read it as a leak: a fixture"
    if UNDER_TEST.search(line):
        return f"the input of a test of code that strips or detects secrets ({rel}): a sample, not a credential"
    return None


def docs_reason(rel: str, line: str) -> str | None:
    """Why a value with no other sign of being real is an example, in documentation or an example file; never a
    known credential format. Asked last, after the URL rules (a still-valid signed link in a doc stays real)."""
    if where_kind(rel) == "docs" and not known_secrets(line):
        return f"documentation or an example file ({rel}): a value shown to explain, not one the code uses"
    return None


__all__ = ["CANARY", "CREDENTIAL_URLS", "FAKE_WORDS", "context_reason", "covers", "credential_url", "docs_reason",
           "fake_value", "known_in_url", "line_mark", "loose_values", "made_folder", "not_covered", "url_reason",
           "where_kind", "words"]
