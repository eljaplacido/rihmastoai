"""The release audit (FR-PUB2-AC-6, AC-7): every version the changelog gives a tag has that tag and a GitHub Release
on the public repository, a missing tag comes with the owner's commands on the commit that first declares the
version, and the README is current with the changelog. GitHub is only read (GET); ``prepare`` cuts a version in a
checkout's own files."""

import base64
import contextlib
import io
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import release_audit  # noqa: E402

NAME = "owner/project"
CHANGELOG = """# Changelog

| Version | Date | In short | Tag |
|---|---|---|---|
| [Unreleased](#unreleased) | | what has merged since the last version | |
| [1.0.0a1](#100a1---2026-11-25) | 2026-11-25 | the first alpha | `v1.0.0a1` |
| [1.0.0.dev0](#100dev0---2026-11-23) | 2026-11-23 | the first snapshot | none: published before tags |

## [Unreleased]

<!-- A change merged from now on goes under one of these headings, never under a dated version below. -->

### Added

- **The swarm** ([agent swarm](docs/guides/agent-swarm.md#nudges)).

### Changed

- Words.

### Fixed

## [1.0.0a1] - 2026-11-25

### Added

- **Health** ([health](docs/guides/health.md)).

## [1.0.0.dev0] - 2026-11-23

### Added

- The start.
"""
README = """# Project

**Status: alpha (1.0.0a1), one maintainer.**

## Capabilities

| Area | What | Guides |
|---|---|---|
| Agents | swarm | [agent swarm](docs/guides/agent-swarm.md), [health](docs/guides/health.md) |

## Status

Version **1.0.0a1**, alpha.

## Documentation
"""
PYPROJECT = '[project]\nname = "x"\nversion = "1.0.0a1"\n'
SECURITY = "| Version | Supported |\n|---|---|\n| 1.0.0a1 (latest) | yes |\n"


def pyproject_at(version: str) -> dict:
    text = f'[project]\nversion = "{version}"\n'.encode("utf-8")
    return {"content": base64.b64encode(text).decode("ascii"), "encoding": "base64"}


class FakeGitHub:
    """GET answers by path; every path asked is kept, and anything but a known path is a 404."""

    def __init__(self, tags=("v1.0.0a1",), releases=("v1.0.0a1",), history=(("c3", "1.0.0a2"), ("c2", "1.0.0a1"),
                                                                            ("c1", "1.0.0a1"), ("c0", "1.0.0.dev0"))):
        self.tags, self.releases, self.history, self.seen = set(tags), set(releases), list(history), []

    def __call__(self, path: str):
        self.seen.append(path)
        if path.startswith(f"repos/{NAME}/git/ref/tags/"):
            return (200, {"ref": path}) if path.rsplit("/", 1)[1] in self.tags else (404, None)
        if path.startswith(f"repos/{NAME}/releases/tags/"):
            return (200, {}) if path.rsplit("/", 1)[1] in self.releases else (404, None)
        if path.startswith(f"repos/{NAME}/commits?path=pyproject.toml"):
            return 200, [{"sha": sha} for sha, _ in self.history]                # newest first, as GitHub lists
        m = re.match(rf"repos/{NAME}/contents/pyproject.toml\?ref=(\w+)$", path)
        if m:
            return 200, pyproject_at(dict(self.history)[m.group(1)])
        return 404, None


class AuditCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="gf-release-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for name, text in (("CHANGELOG.md", CHANGELOG), ("README.md", README), ("pyproject.toml", PYPROJECT),
                           ("SECURITY.md", SECURITY)):
            (self.root / name).write_text(text, encoding="utf-8")

    def audit(self, gh: FakeGitHub) -> dict:
        return release_audit.audit(gh, NAME, self.root, "../public")


class TagsAndReleasesTest(AuditCase):
    def test_FR_PUB2_AC_6_a_tagged_and_released_version_and_a_current_readme_pass(self):
        out = self.audit(FakeGitHub())
        self.assertEqual((out["ok"], out["gaps"]), (True, []))
        self.assertIn("every version is tagged and released", release_audit.report(out))

    def test_FR_PUB2_AC_6_a_missing_tag_names_the_commit_that_first_declares_the_version_and_the_commands(self):
        out = self.audit(FakeGitHub(tags=(), releases=()))
        gap = next(g for g in out["gaps"] if g["setting"] == "tag v1.0.0a1")
        self.assertEqual((gap["found"], gap["wanted"]), ("missing", "c1"))          # c1 first declares it, not c2
        self.assertEqual(gap["fix"], 'git -C ../public tag -s v1.0.0a1 -m "Rihmasto 1.0.0a1" c1 && '
                                     "git -C ../public push origin v1.0.0a1")
        self.assertFalse(any("1.0.0.dev0" in g["setting"] for g in out["gaps"]))   # no tag expected for it
        text = release_audit.report(out)
        self.assertIn("nothing here changed GitHub", text)
        self.assertIn("git -C ../public push origin v1.0.0a1", text)

    def test_FR_PUB2_AC_6_a_tag_with_no_release_says_how_to_see_and_rerun_the_workflow(self):
        out = self.audit(FakeGitHub(releases=()))
        self.assertEqual([g["setting"] for g in out["gaps"]], ["GitHub Release v1.0.0a1"])
        self.assertIn("gh run list -R owner/project --workflow release.yml", out["gaps"][0]["fix"])

    def test_FR_PUB2_AC_6_a_version_no_public_commit_declares_yet_asks_for_the_sync_first(self):
        gh = FakeGitHub(tags=(), releases=(), history=(("c0", "1.0.0.dev0"),))
        gap = self.audit(gh)["gaps"][0]
        self.assertEqual(gap["wanted"], "a public commit that declares it")
        self.assertIn("merge the sync pull request", gap["fix"])

    def test_FR_PUB2_AC_6_only_gets_and_an_unreadable_answer_exits_2(self):
        gh = FakeGitHub(tags=(), releases=())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(release_audit.main(["check", "--repo", NAME], fetch=gh, root=self.root), 1)
        self.assertTrue(gh.seen and all(p.startswith(f"repos/{NAME}/") for p in gh.seen))
        source = (REPO / "tools" / "release_audit.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'"-X"|"--method"|-X (?:PUT|POST|PATCH|DELETE) repos', source), [])

        def broken(path):
            return 502, None
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(release_audit.main(["check", "--repo", NAME], fetch=broken, root=self.root), 2)
        self.assertIn("HTTP 502", err.getvalue())


class ReadmeCurrentTest(AuditCase):
    def test_FR_PUB2_AC_7_a_status_that_names_another_version_is_a_gap(self):
        (self.root / "pyproject.toml").write_text(PYPROJECT.replace("1.0.0a1", "1.0.0a2"), encoding="utf-8")
        found = {g["setting"] for g in release_audit.readme_gaps(self.root)}
        self.assertEqual(found, {"README: the Status line names the version",
                                 "README: the Status section names the version"})

    def test_FR_PUB2_AC_7_a_guide_the_newest_added_entries_link_must_be_in_capabilities(self):
        (self.root / "README.md").write_text(README.replace(", [health](docs/guides/health.md)", ""),
                                             encoding="utf-8")
        gaps = release_audit.readme_gaps(self.root)
        self.assertEqual([g["setting"] for g in gaps], ["README: Capabilities links docs/guides/health.md"])
        self.assertIn("[health](docs/guides/health.md)", gaps[0]["fix"])

    def test_FR_PUB2_AC_7_the_readme_at_head_is_current_with_its_changelog(self):
        self.assertEqual(release_audit.readme_gaps(REPO), [])
        rows = release_audit.versions((REPO / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertTrue(rows and all(r["tag"] is None or r["tag"] == "v" + r["version"] for r in rows))


class PrepareTest(AuditCase):
    def test_FR_PUB2_AC_7_prepare_cuts_the_version_and_keeps_unreleased_open(self):
        changed = release_audit.prepare(self.root, "1.0.0a2", "2026-12-03")
        self.assertEqual(changed, ["CHANGELOG.md", "pyproject.toml", "SECURITY.md", "README.md"])
        log = (self.root / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = release_audit.section(log, "Unreleased")
        self.assertEqual(re.findall(r"(?m)^### (\w+)$", unreleased), ["Added", "Changed", "Fixed"])
        self.assertNotIn("\n- ", unreleased)
        cut = release_audit.section(log, "1.0.0a2")
        self.assertIn("**The swarm**", cut)
        self.assertEqual(re.findall(r"(?m)^### (\w+)$", cut), ["Added", "Changed"])   # an empty Fixed is dropped
        self.assertIn("| [1.0.0a2](#100a2---2026-12-03) | 2026-12-03 | what merged since 1.0.0a1 | `v1.0.0a2` |", log)
        self.assertEqual(release_audit.readme_gaps(self.root), [])                     # the README follows
        self.assertIn("| 1.0.0a2 (latest) | yes |", (self.root / "SECURITY.md").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            release_audit.prepare(self.root, "1.0.0a2", "2026-12-04")                 # a version is cut once
        with self.assertRaises(ValueError):
            release_audit.prepare(self.root, "1.0.0a3", "2026-12-04")                 # nothing left to release


if __name__ == "__main__":
    unittest.main()
