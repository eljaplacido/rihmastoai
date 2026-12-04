"""Fixtures for agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1): generic projects only.

- ``CI``: a CI workflow that runs ``pytest -q`` in ``api`` after installing its requirements;
- ``repo_project(factory, files)``: a project with a git repository at ``repo.git`` (``runner_record.repository``
  reads it there), files given by path;
- ``REPORT_MD`` / ``report_json()``: the same four findings, in Markdown and in JSON;
- ``write_rows(case, w)``: the signed writes for tests/test_brief_ln.py's inventory, in an order where each one's
  target exists: start, refile a card, file the report, accept, dismiss, withdraw;
- ``cli_writes(pid, tmp)``: each signed ``rihmasto agent-review`` command for tests/test_access.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CI = ("name: ci\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    defaults:\n      run:\n"
      "        working-directory: api\n    steps:\n      - uses: actions/checkout@v4\n"
      "      - run: pip install -r requirements.txt\n      - run: pytest -q\n")
FILES = {"api/pay/refund.py": "def refund(order):\n    try:\n        return order.pay()\n    except Exception:\n"
                              "        return None\n",
         "api/requirements.txt": "pytest\n", "README.md": "# Webshop\n", ".github/workflows/ci.yml": CI}
REPORT_MD = """# Audit of the payment flow

- [HIGH] Refund swallows payment errors
  Evidence: api/pay/refund.py:4
  Suggested fix: re-raise the error after logging it
- [critical] Card numbers written to the log
  Evidence: api/pay/logging.py:12
  Requirement: FR-1
- [low] The README does not say how to run the tests
  Evidence: README.md:1
- [medium] Session cookie lacks the secure flag
  Evidence: https://example.com/advisory/1
"""


def report_json() -> str:
    """The same findings as ``REPORT_MD``, as the JSON the brief's format describes."""
    rows = [{"severity": "high", "title": "Refund swallows payment errors",
             "evidence": ["api/pay/refund.py:4"], "suggestion": "re-raise the error after logging it"},
            {"severity": "critical", "title": "Card numbers written to the log", "evidence": ["api/pay/logging.py:12"],
             "requirement": "FR-1"},
            {"severity": "low", "title": "The README does not say how to run the tests", "evidence": ["README.md:1"]},
            {"severity": "medium", "title": "Session cookie lacks the secure flag",
             "evidence": ["https://example.com/advisory/1"]}]
    return "```json\n" + json.dumps({"findings": rows}, indent=1) + "\n```\n"


def repo_project(factory: Any, files: dict[str, str] | None = None, *, title: str = "Webshop") -> Any:
    """A project with its repository at ``repo.git`` (one commit of ``files``)."""
    import rpj_fixture

    project = factory.new_project(title, mode="mixed", maturity="demo")
    rpj_fixture.repo(project.path("repo.git"), dict(FILES if files is None else files))
    return project


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """POST /api/projects/<pid>/agent-reviews[/…] on the built project, each signed by a named person."""
    from kernel.canon import Canon

    b = w["built"].pid
    card = Canon(w["built"]).card("change", "Audit the loans page for injection", refs={"requirements": []},
                                  payload={"text": "Please audit the loans page for SQL injection", "person": "Ida",
                                           "persona": "business_owner"})["id"]
    base = f"/api/projects/{b}/agent-reviews"

    def rid(got: dict[str, Any]) -> str:
        return str(got["post_agent_review"]["review"]["id"])

    def sha(got: dict[str, Any]) -> str:
        return str(got["post_agent_review_report"]["report"])[:12]

    return [
        ("post_agent_review", "POST", base,
         lambda who, got: {"text": "Audit the loans page for SQL injection", "to": "codex", "person": who,
                           "persona": "business_owner"}),
        ("post_agent_review_from_change", "POST", f"{base}/from-change",
         lambda who, got: {"card": card, "to": "generic", "person": who, "persona": "business_owner"}),
        ("post_agent_review_report", "POST", lambda got: f"{base}/{rid(got)}/report",
         lambda who, got: {"text": REPORT_MD, "person": who, "persona": "business_owner"}),
        ("post_agent_review_accept", "POST", lambda got: f"{base}/{rid(got)}/accept",
         lambda who, got: {"report": sha(got), "findings": ["F1"], "person": who, "persona": "business_owner"}),
        ("post_agent_review_dismiss", "POST", lambda got: f"{base}/{rid(got)}/dismiss",
         lambda who, got: {"report": sha(got), "findings": ["F4"], "reason": "the README is out of scope",
                           "person": who, "persona": "business_owner"}),
        ("post_agent_review_withdraw", "POST", lambda got: f"{base}/{rid(got)}/withdraw",
         lambda who, got: {"why": "done for now", "person": who, "persona": "business_owner"}),
    ]


def events(project, kind: str) -> list:
    return [r["event"]["payload"] for r in project.ledger().records() if r["event"]["kind"] == kind]


def cli_writes(pid: str, tmp: Path) -> dict[str, list[str]]:
    """Each signed `rihmasto agent-review` command; the access test refuses every one before it acts."""
    who = ["--person", "Mallory Example", "--persona", "business_owner"]
    report = Path(tmp) / "agent-review-report.md"
    report.write_text(REPORT_MD, encoding="utf-8")
    return {
        "agent-review start": ["agent-review", "start", pid, "--to", "codex", "--text", "Audit the API", *who],
        "agent-review from-change": ["agent-review", "from-change", pid, "C-0001", *who],
        "agent-review copy": ["agent-review", "copy", pid, "RW-0001", *who],
        "agent-review report": ["agent-review", "report", pid, "RW-0001", "--file", str(report), *who],
        "agent-review accept": ["agent-review", "accept", pid, "RW-0001", "F1", *who],
        "agent-review dismiss": ["agent-review", "dismiss", pid, "RW-0001", "F2", "--reason", "out of scope", *who],
        "agent-review withdraw": ["agent-review", "withdraw", pid, "RW-0001", *who],
    }


__all__ = ["CI", "FILES", "REPORT_MD", "cli_writes", "events", "repo_project", "report_json", "write_rows"]
