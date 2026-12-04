"""The cross-chain test of the 2 December build (build plan section 3.3, C10): each phrase asked through Ask Rihma is
taken by the answerer that owns it, even with every build area's answerer in the chain.

Every answerer is spied on in its own module: the first one that answers at the outermost level is the one that
took the question. No real machine, address or account is reached: ssh is the test stand-in (tests/fake_ssh.py)
over empty machines, gh answers "not signed in", a name never resolves except this computer's, and Test
connection's probes are the conn fakes'.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import conn_fakes as cf  # noqa: E402
import mch_fakes as F  # noqa: E402
from deploy_fakes import Site  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import assistant, conn_test, deploy_discover, deploy_follow, gh_run, project_origin, wip  # noqa: E402

PERSON = "Aino"
# (label, module, function): every answerer a phrase below may land on
SPIED = (
    ("mch", "kernel.machine_copy_chat", "answer"),
    ("upstream_q", "kernel.upstream_chat", "answer"),
    ("cld", "kernel.cloud_chat", "answer"),
    ("rev", "kernel.agent_review_chat", "answer"),
    ("run", "kernel.deploy_chat", "answer"),
    ("conn", "kernel.conn_test_chat", "answer"),
    ("do_q", "kernel.ask_do", "answer"),
    ("verbs_q", "kernel.ask_do_verbs", "answer"),
    ("state_q", "kernel.ask_state", "answer"),
    ("status_q", "kernel.status_chat", "answer"),
    ("ins", "kernel.insight_import.chat", "answer"),
    ("insights_q", "kernel.insights_chat", "answer"),
    ("dev", "kernel.devlive_chat", "answer"),
    ("agent_rules_q", "kernel.agent_rules_chat", "answer"),
    ("asks_q", "kernel.asks_chat", "answer"),
    ("agentops_q", "kernel.agentops_chat", "answer"),
    ("signals_q", "kernel.signals_chat", "answer"),
    ("wip_q", "kernel.wip_chat", "answer"),
    ("swarm_chat", "kernel.swarm_chat", "answer"),
    ("assistant_status", "kernel.assistant_status", "status_answer"),
    ("handoff_q", "kernel.handoff_chat", "answer"),
    ("dev_q", "kernel.devask", "answer"),
    ("start_here", "kernel.start_here_chat", "answer"),
    ("destinations_cli", "kernel.destinations_cli", "chat_answer"),
)
AREAS = {"mch", "cld", "rev", "run", "conn", "dev", "ins"}


class Spies:
    """Which spied answerer took the question: the first to answer while no other spied answerer was running."""

    def __init__(self) -> None:
        self.depth = 0
        self.took: list[str] = []

    def wrap(self, label: str, fn: Any) -> Any:
        def spy(*args: Any, **kwargs: Any) -> Any:
            self.depth += 1
            try:
                got = fn(*args, **kwargs)
            finally:
                self.depth -= 1
            if got and self.depth == 0:
                self.took.append(label)
            return got
        return spy


def _local_only(real: Any) -> Any:
    def resolve(host: Any, *args: Any, **kwargs: Any) -> Any:
        if str(host) in ("127.0.0.1", "localhost", "::1"):
            return real(host, *args, **kwargs)
        raise socket.gaierror(socket.EAI_NONAME, "not resolved in this test")
    return resolve


class ChainTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = self.tmp / "machines"
        stack.enter_context(mock.patch.dict(os.environ, {"RIHMA_SSH_PROGRAM": json.dumps(F.FAKE),
                                                         "FAKE_SSH_ROOT": str(root)}))
        stack.enter_context(mock.patch.object(socket, "getaddrinfo", _local_only(socket.getaddrinfo)))
        stack.enter_context(mock.patch.dict(gh_run.RUNNER, {"gh": lambda argv, timeout, stdin, env:
                                                            (1, "", "You are not logged into any GitHub hosts.")}))
        probes, _ = cf.probes(ssh="ok")
        stack.enter_context(mock.patch.object(conn_test, "PROBES", probes))
        self.spies = Spies()
        for label, module, name in SPIED:
            mod = __import__(module, fromlist=[name])
            stack.enter_context(mock.patch.object(mod, name, self.spies.wrap(label, getattr(mod, name))))
        # Shop: adopted from the laptop, where its official copy lives, and followed where it runs in production
        F.machine_repo(root, "laptop", "C:/work/shop")
        F.machine_repo(root, "build-server", "/srv/app")
        F.register(self.factory, "laptop", "dev@laptop", os_="windows", agents=["claude-code"])
        F.register(self.factory, "build-server", "dev@build-server", agents=["codex"])
        project_origin.clear_cache()
        wip._cache.clear()
        deploy_discover.forget()
        self.addCleanup(deploy_discover.forget)
        self.p = F.adopt_from(self.factory, "Shop", "machine:laptop:C:/work/shop")
        site = Site(self)
        deploy_follow.follow(self.p, {"name": "web-prod", "environment": "production", "url": site.url("/"),
                                      "private": True, "readers": [{"kind": "version_url",
                                                                    "url": site.url("/version.json")}]},
                             person=PERSON, persona="developer")

    def took(self, question: str, *, project: bool = True, persona: str = "developer") -> str | None:
        self.spies.took.clear()
        assistant.ask(self.factory, question, persona=persona, project_id=self.p.pid if project else None,
                      person=PERSON)
        return self.spies.took[0] if self.spies.took else None

    def owners(self, table: dict[str, tuple[str, ...]]) -> None:
        for owner, phrases in table.items():
            for q in phrases:
                with self.subTest(q=q):
                    self.assertEqual(self.took(q), owner, q)

    def test_build_1202_machines_cloud_reviews_and_deployments_go_to_their_own_area(self):
        self.owners({
            "mch": ("where does shop live?", "where does it live?", "is the work on the laptop in Rihmasto?",
                    "check /srv/app on build-server"),
            "upstream_q": ("is it up to date?",),
            "cld": ("what did the cloud agents do today?", "which agent PRs wait for my review?",
                    "is CI green on PR 14?"),
            "rev": ("have codex on build-server audit the API", "hand the security audit of the API to codex",
                    "C-0012 is an audit, not a defect"),
            "start_here": ("hand T-002 to codex",),              # a task's own hand-off, never an agent review
            "agentops_q": ("run the optimise audit",),
            "run": ("is production up", "follow the deployment at https://shop.example as production",
                    "what changed since the last deploy", "test the deployment", "is where it runs up"),
            "destinations_cli": ("where is this running?",),
        })

    def test_build_1202_connections_development_and_insights_go_to_their_own_area(self):
        self.owners({
            "asks_q": ("is the laptop up?", "can you reach build-server"),
            "conn": ("test git@github.com:org/app.git", "test the connection to https://10.0.0.5",
                     "is db.internal:5432 reachable"),
            "verbs_q": ("test this project's connections",),
            "dev": ("who is working on what right now", "what is happening on build-server",
                    "did the tests pass on build-server"),
            "wip_q": ("what am I in the middle of?",),
            "swarm_chat": ("what are my agents doing", "who is working on this?"),
            "ins": ("what came in from elsewhere", "read my notes feed", "stop reading the notes feed",
                    "accept IN-0001", "accept IN-0001 as a change"),
        })

    def test_build_1202_the_older_answerers_keep_their_phrases(self):
        for q in ("audit this project", "mark the review done"):    # Gnomon's audits (FR-EVL1), the Review's mark
            with self.subTest(q=q):
                self.assertNotIn(self.took(q), AREAS, q)
        said = assistant.ask(self.factory, "is it up to date?", persona="developer", project_id=self.p.pid,
                             person=PERSON)
        self.assertIn("official copy is on laptop", said["answer"])     # mch's line inside upstream's answer
        where = assistant.ask(self.factory, "where is this running?", persona="developer", project_id=self.p.pid,
                              person=PERSON)
        self.assertIn("web-prod (production, followed)", where["answer"])   # the followed row is named


if __name__ == "__main__":
    unittest.main()
