"""Check that every released version is tagged and published, and that the README is current (FR-PUB2). Read only.

    python tools/release_audit.py check                            # the public repository and this checkout
    python tools/release_audit.py check --repo owner/name --clone ../rihmasto-public
    python tools/release_audit.py prepare 1.0.0a2 [--date 2026-12-03]  # cut a version in this checkout's files

``check`` reads, with the GitHub CLI (``gh api``, GET only), whether each version CHANGELOG.md's table gives a tag
has that tag and a GitHub Release. For a missing tag it finds the public commit whose pyproject.toml first declares
that version and prints the owner's commands to tag it and push the tag (the push starts the release workflow). It
also checks this checkout: README's Status names pyproject.toml's version, and every guide that the Added entries of
[Unreleased] and of the newest version link is linked from the README's Capabilities table. It changes nothing on
GitHub: tags are the owner's to make.

``prepare`` is the one step that writes, and only local files: it moves [Unreleased]'s entries under a new dated
heading (leaving the empty headings in place), adds the version to the changelog's table with its tag, sets
pyproject.toml's version, SECURITY.md's supported row and the README's Status. Review the diff, then commit it.

Exit 0 when everything matches, 1 when something differs, 2 when it cannot be read.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPO = "eljaplacido/rihmastoai"
CLONE = "../rihmasto-public"
ROW = re.compile(r"^\| \[(?P<version>[^\]]+)\]\(#[^)]*\) \| (?P<date>[^|]*)\|[^|]*\| (?P<tag>[^|]*)\|\s*$", re.M)
TAG = re.compile(r"`(v[^`]+)`")
SECTION = re.compile(r"(?m)^## \[(?P<version>[^\]]+)\](?: - (?P<date>\d{4}-\d{2}-\d{2}))?\s*$")
GUIDE = re.compile(r"\]\((docs/guides/[\w.-]+\.md)(?:#[^)]*)?\)")
VERSION = re.compile(r'(?m)^version = "([^"]+)"\s*$')
EMPTY_UNRELEASED = ("## [Unreleased]\n\n<!-- A change merged from now on goes under one of these headings, never under "
                    "a dated version below. -->\n\n### Added\n\n### Changed\n\n### Fixed\n\n")

Fetch = Callable[[str], "tuple[int, Any]"]


def gh_fetch(path: str) -> tuple[int, Any]:
    """GET ``path`` with the GitHub CLI: (HTTP status, JSON body or None). tools/repo_settings.py uses it too."""
    proc = subprocess.run(["gh", "api", "--include", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    head, _, body = (proc.stdout or "").replace("\r\n", "\n").partition("\n\n")
    first = head.split("\n", 1)[0].split()
    if len(first) < 2 or not first[1].isdigit():
        raise RuntimeError(f"gh api {path}: {(proc.stderr or proc.stdout).strip() or 'no answer'}")
    try:
        data = json.loads(body) if body.strip() else None
    except ValueError:
        data = None
    return int(first[1]), data


def gap(setting: str, found: Any, wanted: Any, fix: str) -> dict[str, Any]:
    return {"setting": setting, "found": found, "wanted": wanted, "fix": fix}


def _read(root: Path, name: str) -> str:
    return (root / name).read_text(encoding="utf-8")


# -- the changelog and the README -----------------------------------------------------------------------------------

def versions(changelog: str) -> list[dict[str, str | None]]:
    """The changelog's version table: each released version with its date and its tag (None: no tag is expected)."""
    out = []
    for m in ROW.finditer(changelog):
        if m.group("version") == "Unreleased":
            continue
        tag = TAG.search(m.group("tag"))
        out.append({"version": m.group("version"), "date": m.group("date").strip(),
                    "tag": tag.group(1) if tag else None})
    return out


def section(changelog: str, version: str) -> str:
    """The body of one ``## [version]`` section, or ''."""
    heads = list(SECTION.finditer(changelog))
    for i, m in enumerate(heads):
        if m.group("version") == version:
            end = heads[i + 1].start() if i + 1 < len(heads) else len(changelog)
            return changelog[m.end():end]
    return ""


def added_guides(changelog: str) -> list[str]:
    """The guides the Added entries of [Unreleased] and of the newest version link, in order, once each."""
    dated = [m.group("version") for m in SECTION.finditer(changelog) if m.group("version") != "Unreleased"]
    out: list[str] = []
    for version in ["Unreleased", *dated[:1]]:
        added = section(changelog, version).split("### Added", 1)[-1].split("\n### ", 1)[0]
        out += [g for g in GUIDE.findall(added) if g not in out]
    return out


def readme_gaps(root: Path) -> list[dict[str, Any]]:
    """What the README lacks: the declared version in its Status, and a Capabilities link to each new guide."""
    readme, changelog = _read(root, "README.md"), _read(root, "CHANGELOG.md")
    declared = VERSION.search(_read(root, "pyproject.toml"))
    version = declared.group(1) if declared else None
    out = []
    status = next((ln for ln in readme.splitlines() if ln.startswith("**Status:")), "")
    if version is None or f"({version})" not in status:
        out.append(gap("README: the Status line names the version", status[:60] or None, version,
                        "edit README.md's **Status:** line"))
    body = readme.split("\n## Status", 1)[-1].split("\n## ", 1)[0]
    if version is None or f"Version **{version}**" not in body:
        out.append(gap("README: the Status section names the version", None, version,
                        "edit README.md's Status section: Version **<version>**"))
    table = readme.split("\n## Capabilities", 1)[-1].split("\n## ", 1)[0]
    for guide in added_guides(changelog):
        if f"]({guide}" not in table:
            out.append(gap(f"README: Capabilities links {guide}", "not linked", "linked",
                            f"add [{Path(guide).stem.replace('-', ' ')}]({guide}) to its row in README.md"))
    return out


# -- GitHub: tags, releases and the commit that declares a version --------------------------------------------------

def _exists(fetch: Fetch, path: str) -> bool:
    status, _ = fetch(path)
    if status not in (200, 404):
        raise RuntimeError(f"cannot read {path} (HTTP {status})")
    return status == 200


def declared_at(fetch: Fetch, repo: str, sha: str) -> str | None:
    status, body = fetch(f"repos/{repo}/contents/pyproject.toml?ref={sha}")
    if status != 200 or not isinstance(body, dict) or "content" not in body:
        return None
    m = VERSION.search(base64.b64decode(body["content"]).decode("utf-8", "replace"))
    return m.group(1) if m else None


def declaring_commit(fetch: Fetch, repo: str, version: str) -> str | None:
    """The public commit whose pyproject.toml first declares ``version`` (the commit the version was cut in)."""
    status, commits = fetch(f"repos/{repo}/commits?path=pyproject.toml&per_page=100")
    if status != 200 or not isinstance(commits, list):
        raise RuntimeError(f"cannot read the commits of repos/{repo} (HTTP {status})")
    before = None
    for c in reversed(commits):                                   # oldest first
        now = declared_at(fetch, repo, c["sha"])
        if now == version and before != version:
            return c["sha"]
        before = now
    return None


def tag_gaps(fetch: Fetch, repo: str, rows: list[dict[str, str | None]], clone: str) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        tag, version = row["tag"], row["version"]
        if not tag:
            continue
        if not _exists(fetch, f"repos/{repo}/git/ref/tags/{tag}"):
            sha = declaring_commit(fetch, repo, str(version))
            fix = (f"git -C {clone} tag -s {tag} -m \"Rihmasto {version}\" {sha} && git -C {clone} push origin {tag}"
                   if sha else f"merge the sync pull request that sets pyproject.toml's version to {version}, then "
                               "run this check again for the commands")
            out.append(gap(f"tag {tag}", "missing", sha or "a public commit that declares it", fix))
        elif not _exists(fetch, f"repos/{repo}/releases/tags/{tag}"):
            out.append(gap(f"GitHub Release {tag}", "missing", "published",
                            f"gh run list -R {repo} --workflow release.yml  (then: gh run rerun <run id> -R {repo})"))
    return out


def audit(fetch: Fetch, repo: str = REPO, root: Path = ROOT, clone: str = CLONE) -> dict[str, Any]:
    """Every missing tag, release and README line, each with the owner's command."""
    gaps = tag_gaps(fetch, repo, versions(_read(root, "CHANGELOG.md")), clone) + readme_gaps(root)
    return {"repo": repo, "ok": not gaps, "gaps": gaps}


def report(result: dict[str, Any]) -> str:
    if result["ok"]:
        return f"{result['repo']}: every version is tagged and released, and the README is current.\n"
    lines = [f"{result['repo']}: {len(result['gaps'])} release item(s) to fix. The owner makes tags; run each "
             "command below (nothing here changed GitHub):"]
    for g in result["gaps"]:
        lines.append(f"- {g['setting']}: found {json.dumps(g['found'])}, wanted {json.dumps(g['wanted'])}")
        lines.append(f"    {g['fix']}")
    return "\n".join(lines) + "\n"


# -- prepare: cut a version in this checkout ------------------------------------------------------------------------

def cut_changelog(changelog: str, version: str, date: str, before: str | None) -> str:
    """The changelog with [Unreleased]'s entries under ``## [version] - date``, its table row and tag added, and
    [Unreleased] left with its empty headings. Refuses a version that has a section, or nothing to release."""
    if section(changelog, version):
        raise ValueError(f"CHANGELOG.md already has a section for {version}")
    head, _, rest = changelog.partition("## [Unreleased]")
    nxt = SECTION.search(rest, 1)
    entries = re.sub(r"<!--.*?-->", "", rest[:nxt.start()] if nxt else rest, flags=re.S)
    if not re.search(r"(?m)^- ", entries):
        raise ValueError("[Unreleased] has no entry to release")
    kept = re.sub(r"(?m)^### (\w+)\n+(?=### |\Z)", "", re.sub(r"\n{3,}", "\n\n", entries.strip("\n") + "\n"))
    anchor = re.sub(r"[^a-z0-9 -]", "", f"{version} - {date}".lower()).replace(" ", "-")
    short = f"what merged since {before}" if before else "the first version"
    row = f"| [{version}](#{anchor}) | {date} | {short} | `v{version}` |\n"
    head = re.sub(r"(?m)^(\| \[Unreleased\]\(#unreleased\)[^\n]*\n)", lambda m: m.group(1) + row, head, count=1)
    dated = f"## [{version}] - {date}\n\n" + kept.rstrip("\n") + "\n\n"
    return head + EMPTY_UNRELEASED + dated + (rest[nxt.start():] if nxt else "")


def _version_edits(version: str, before: str | None) -> dict[str, list[tuple[re.Pattern[str], str]]]:
    edits = {"pyproject.toml": [(VERSION, f'version = "{version}"')]}
    if before:
        edits["SECURITY.md"] = [(re.compile(rf"(?m)^\| {re.escape(before)} \(latest\) \| yes \|"),
                                 f"| {version} (latest) | yes |")]
        edits["README.md"] = [(re.compile(rf"\({re.escape(before)}\)"), f"({version})"),
                              (re.compile(rf"Version \*\*{re.escape(before)}\*\*"), f"Version **{version}**")]
    return edits


def prepare(root: Path, version: str, date: str) -> list[str]:
    """Cut ``version`` in this checkout: the changelog, pyproject.toml, SECURITY.md's supported row and the README's
    Status. Returns the files changed; nothing is committed."""
    old = VERSION.search(_read(root, "pyproject.toml"))
    before = old.group(1) if old else None
    cut = cut_changelog(_read(root, "CHANGELOG.md"), version, date, before)
    (root / "CHANGELOG.md").write_text(cut, encoding="utf-8", newline="\n")
    changed = ["CHANGELOG.md"]
    for name, subs in _version_edits(version, before).items():
        path = root / name
        if not path.is_file():
            continue
        text = new = path.read_text(encoding="utf-8")
        for pattern, value in subs:
            new = pattern.sub(value, new, count=1)
        if new != text:
            path.write_text(new, encoding="utf-8", newline="\n")
            changed.append(name)
    return changed


def main(argv: list[str] | None = None, fetch: Fetch = gh_fetch, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(prog="release_audit", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="tags, releases and the README against the changelog (read only)")
    c.add_argument("--repo", default=REPO)
    c.add_argument("--clone", default=CLONE, help="the public repository's local clone, for the printed commands")
    c.add_argument("--json", action="store_true", help="print the result as JSON")
    p = sub.add_parser("prepare", help="cut a version in this checkout's changelog, pyproject, SECURITY and README")
    p.add_argument("version")
    p.add_argument("--date", default=datetime.date.today().isoformat())
    args = ap.parse_args(argv)
    if args.cmd == "prepare":
        try:
            changed = prepare(root, args.version, args.date)
        except (ValueError, OSError) as exc:
            print(f"release_audit: {exc}", file=sys.stderr)
            return 2
        print(f"cut {args.version}: changed {', '.join(changed)}. Review the diff, then commit it.")
        return 0
    try:
        result = audit(fetch, args.repo, root, args.clone)
    except (RuntimeError, OSError) as exc:
        print(f"release_audit: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.json else report(result), end="\n" if args.json else "")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
