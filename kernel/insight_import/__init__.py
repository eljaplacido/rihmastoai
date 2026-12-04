"""Insights from elsewhere (FR-INS3, FR-INS4): analyses and improvement ideas produced by another assistant, a notes
folder, a monitoring system, a research job or a coding agent, imported per project through one generic contract.

A **feed** (``IF-<n>``) is a folder of Markdown files with front matter or JSON Lines on this machine, a folder on a
listed machine read over sftp, a git repository read into a fetch-only mirror, or an https address read with one GET.
Tools also **push** JSON or Markdown to the intake door (``/i/v1/insights``) with a token scoped to one project and
one feed, an agent **offers** one over MCP, and a person **pastes** one. Every imported insight (``IN-<nnnn>``) is
masked, attributed to its feed and its source, de-duplicated, and unvetted until a named person accepts it (it becomes
a change card or a question, through the change loop) or dismisses it with a reason.

Records are Rihmasto's own (the project's records, ``_factory`` for a feed of all projects), never the project's
repository. The ledger holds ids, kinds and counts, never words, paths, addresses or tokens. A feed that cannot be
read now says so with its verdict and fix, never zero.

Modules: ``record`` (the one shape), ``parse``, ``transport`` and ``transport_git`` (reading), ``feeds`` (the
lifecycle and the daily automation), ``collect`` (a read), ``inbox`` (ingest, paste), ``vet`` (accept, dismiss,
route), ``push`` (the token kind and the door's calls), ``view``, ``chat`` and ``cli``.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import DecisionRefused

ITEMS = "insights_in.json"           # a holder's imported items {n, items, dismissed_fps}
FEEDS = "insight_feeds.json"         # a holder's feeds {n, feeds}
PLATFORM = "_factory"                # the holder of feeds for all projects and of unrouted items

WRITE_ROUTES = ("post_insight_feed", "post_insight_feed_read", "post_insight_feed_stop", "post_insight_token",
                "post_insight_token_revoke", "post_insights_accept", "post_insights_dismiss", "post_insights_paste",
                "post_insights_route", "post_insights_push")
CONTROLS = ("insights_in", "insights_in_feed_add", "insights_in_feed_read", "insights_in_feed_stop",
            "insights_in_token", "insights_in_token_revoke", "insights_in_accept", "insights_in_dismiss",
            "insights_in_paste", "insights_in_route")
WRITE_COMMANDS = ("insights-in add", "insights-in read", "insights-in stop", "insights-in token",
                  "insights-in revoke", "insights-in import", "insights-in accept", "insights-in dismiss",
                  "insights-in route")


class FeedRefused(DecisionRefused):
    """A feed that may not be added, read, stopped or given a token: why, and what to do instead."""


class InsightRefused(DecisionRefused):
    """Items that may not be accepted, dismissed or routed, each named with why."""


def holder(factory: Any, pid: str | None, *, create: bool = True) -> Any:
    """The project whose records keep the feeds and items: ``pid``, or Rihmasto's own (``_factory``) for none."""
    from kernel.learn import factory_project

    if not pid or pid == PLATFORM:
        return factory_project(factory, create=create)
    return factory.project(pid)


def signer(person: str, persona: str) -> None:
    """A write is signed by a named person in one of the personas."""
    from kernel.people import PERSONAS, is_person

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a named person imports, vets or routes insights")
    if persona not in PERSONAS:
        raise DecisionRefused(f"persona must be one of {', '.join(PERSONAS)}")


def _extend() -> None:
    from kernel import modules

    modules.extend("change", routes=WRITE_ROUTES, controls=CONTROLS, commands=WRITE_COMMANDS)


_extend()

__all__ = ["CONTROLS", "FEEDS", "FeedRefused", "ITEMS", "InsightRefused", "PLATFORM", "WRITE_COMMANDS",
           "WRITE_ROUTES", "holder", "signer"]
