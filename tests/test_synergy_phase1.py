"""Phase 1 tests: gate trace/diff ergonomics, Gnomon 0.6.12 lane surfaces, audit telemetry, and MCP pagination."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_mcp import call  # noqa: E402

from adapters.gnomon_ingest import AUDIT_KINDS, canonical_json, engine_telemetry, ingest, verify_audit  # noqa: E402
from kernel import agentops, confidential, context_parts, context_surfaces, gate  # noqa: E402
from kernel.lanes import GIT_ID, ROUTING_FILE, check_routing, config_toml, load_routing, write_product_surface  # noqa: E402
from mcp.server import RihmaMCP  # noqa: E402


def _init_git_repo(root: Path, files: dict[str, str], message: str = "init") -> str:
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", message], cwd=root, check=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def _commit_files(root: Path, files: dict[str, str], message: str) -> str:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", message], cwd=root, check=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def _signed_chain(records: list[dict]) -> list[dict]:
    import hashlib

    prev = None
    out = []
    for seq, rec in enumerate(records):
        body = {**rec, "seq": seq, "prev": prev}
        h = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
        out.append({**body, "hash": h})
        prev = h
    return out


class SynergyPhase1Test(FactoryTestCase):
    def test_FR_SYG1_AC_1_gate_matches_lowercase_criterion_tests_and_embeds_bounded_diff(self) -> None:
        pat = gate.token("R-2-AC-1")
        self.assertIsNotNone(pat.search("test_r_2_ac_1_lowercase"))
        self.assertIsNotNone(pat.search("test_R_2_AC_1_upper"))
        self.assertIsNone(pat.search("test_r_2_ac_10_other"))

        repo = self.tmp / "gate-repo"
        contract = {
            "schema": "gnomonfactory.contract/1",
            "contract": "demo",
            "revision": "sha256:" + "0" * 64,
            "requirements": [{"id": "R-2", "statement": "Greeter answers hello", "provenance": "customer-confirmed",
                              "acceptance": [{"id": "R-2-AC-1", "given": "name", "when": "greeted",
                                              "then": "returns hello name", "check": {"kind": "test"}}]}],
            "tasks": [{"id": "T-1", "title": "Greet", "criteria": ["R-2-AC-1"],
                       "scope": {"write": ["app/**", "tests/**"]}}],
        }
        base = _init_git_repo(repo, {
            "app/__init__.py": "",
            "app/greet.py": "def greet(name):\n    return ''\n",
            "tests/__init__.py": "",
            "tests/test_greet.py": "import unittest\nclass T(unittest.TestCase):\n    def test_seed(self):\n        self.assertTrue(True)\n",
        }, "seed")
        big_pad = "\n".join(f"# pad {i} " + "x" * 20 for i in range(600))
        head = _commit_files(repo, {
            "app/greet.py": f"def greet(name):\n    return f'hello {{name}}'\n{big_pad}\n",
            "tests/test_greet.py": (
                "import unittest\nfrom app.greet import greet\nclass T(unittest.TestCase):\n"
                "    def test_r_2_ac_1_says_hello(self):\n"
                "        self.assertEqual(greet('Ada'), 'hello Ada')\n"
            ),
            ".gnomon-audit/run.jsonl": '{"kind":"session_start"}\n',
        }, "implement R-2-AC-1")

        seen_prompts: list[str] = []

        def fake_verifier(prompt: str) -> str:
            seen_prompts.append(prompt)
            return '```json\n{"findings": []}\n```'

        res = gate.judge(repo, contract, "T-1", base, head, verifier_runner=fake_verifier)
        self.assertTrue(res.warranted, res)
        by_name = {s.name: s.verdict for s in res.signals}
        self.assertEqual((by_name["tests"], by_name["trace"], by_name["fail_first"]), ("passed", "passed", "passed"))
        prompt = seen_prompts[0]
        self.assertIn("Ignore `.gnomon/`, `.gnomon-audit/`, `.gnomon-sessions/` and `.factory-tasks/`", prompt)
        self.assertIn("Changes (`git diff` from base;", prompt)
        self.assertIn("app/greet.py", prompt)
        self.assertIn("diff truncated", prompt)
        self.assertNotIn("session_start", prompt)
        chg_prompt = gate.change_verifier_prompt(contract, base, "Aino", repo_dir=repo, head=head)
        self.assertIn("Ignore `.gnomon/`, `.gnomon-audit/`", chg_prompt)
        self.assertIn("app/greet.py", chg_prompt)

    def test_FR_SYG1_AC_2_lanes_compile_gnomon_0612_context_and_escalate_blocks(self) -> None:
        from factory_fakes import no_local_routing

        with no_local_routing():
            base = load_routing(ROUTING_FILE)
        self.assertNotIn("[context]", config_toml(base, ["builder", "verifier"]))
        r = copy.deepcopy(base)
        r["context"] = {"compact_on_kv_pct": 85, "leg_ledger": True, "max_tool_output_bytes": 65536}
        r["endpoints"]["local_heavy"] = {"kind": "openai", "url": "http://127.0.0.1:8080/v1"}
        r["endpoints"]["cloud_esc"] = {"kind": "openai", "url": "https://api.example.invalid/v1"}
        r["models"]["qwen-heavy"] = {"family": "qwen"}
        r["roles"]["builder"]["escalate"] = {
            "model": "qwen-heavy", "endpoint": "cloud_esc",
            "on": ["stall", "kv_pressure"], "max_steps_after": 30, "carry": "leg_ledger",
        }
        check_routing(r)
        cfg = tomllib.loads(config_toml(r, ["builder", "verifier"]))
        self.assertEqual(cfg["context"], {"compact_on_kv_pct": 85, "leg_ledger": True, "max_tool_output_bytes": 65536})
        self.assertIn("cloud_esc", cfg["endpoints"])

        lane_dir = self.tmp / "surface"
        write_product_surface(lane_dir, r, ["app/**"])
        roles_toml = tomllib.loads((lane_dir / ".gnomon" / "roles.toml").read_text(encoding="utf-8"))
        self.assertEqual(roles_toml["roles"]["builder"]["escalate"]["model"], "qwen-heavy")
        self.assertEqual(roles_toml["roles"]["builder"]["escalate"]["on"], ["stall", "kv_pressure"])

        bad_fam = copy.deepcopy(r)
        v_model = bad_fam["roles"]["verifier"]["model"]
        bad_fam["models"][v_model] = {"family": "qwen"}
        bad_fam["models"][bad_fam["roles"]["builder"]["model"]] = {"family": "gpt"}
        with self.assertRaises(ValueError):
            check_routing(bad_fam)

        v_esc = copy.deepcopy(r)
        v_esc["roles"]["verifier"]["escalate"] = {"model": "qwen-heavy", "endpoint": "local_heavy"}
        with self.assertRaises(ValueError):
            check_routing(v_esc)

        stripped = confidential.without_hosted_fallbacks(r)
        self.assertNotIn("escalate", stripped["roles"]["builder"])
        r["roles"]["builder"]["escalate"]["endpoint"] = "local_heavy"
        kept = confidential.without_hosted_fallbacks(r)
        self.assertIn("escalate", kept["roles"]["builder"])

    def test_FR_SYG1_AC_3_gnomon_ingest_verifies_attempt_event_duration_ms_and_engine_telemetry(self) -> None:
        self.assertEqual(len(AUDIT_KINDS), 37)
        self.assertIn("attempt_event", AUDIT_KINDS)
        trail = self.tmp / "s1.jsonl"
        chain_rows = _signed_chain([
            {"kind": "session_start", "ts": "2026-12-14T10:00:00Z"},
            {"kind": "attempt_event", "ts": "2026-12-14T10:00:01Z", "attempt": 1},
            {"kind": "session_end", "ts": "2026-12-14T10:00:05Z"},
        ])
        trail.write_text("\n".join(json.dumps(x) for x in chain_rows) + "\n", encoding="utf-8")
        verified = verify_audit(trail)
        self.assertTrue(verified["intact"])
        self.assertEqual(verified["unknown_kinds"], [])

        p = self.new(title="Telemetry test")
        base_rec = {
            "session": "s1", "harness": "gnomon/0.6.12", "role": "builder", "model": "qwen3.5",
            "endpoint": "local", "code": 0, "verify": "passed", "bucket": "result",
            "volatile": {"duration_ms": 4250, "tokens_in": 1200, "tokens_out": 300,
                         "model_calls": {"calls": [{"cached_tokens": 900}]}},
        }
        ev_plain = ingest(p, base_rec, trail, task="T-1", round_no=0)
        self.assertEqual(ev_plain["engine_duration_ms"], 4250)
        self.assertIsNone(ev_plain["engine"])

        tel_rec = copy.deepcopy(base_rec)
        tel_rec["volatile"]["model_calls"]["calls"] = [
            {"cached_tokens": 900, "engine_telemetry": {"kv_peak_pct": 64.5, "decode_tps": 80.0,
                                                         "cache_hit_ratio": 0.75, "queue_ms": 12.0, "compactions": 1}},
            {"cached_tokens": 400, "engine_telemetry": {"kv_pressure_pct": 72.0, "decode_tps": 90.0,
                                                         "cache_hit_ratio": 0.85, "queue_ms": 8.0, "compactions": 0}},
        ]
        ev_tel = ingest(p, tel_rec, trail, task="T-1", round_no=1)
        self.assertEqual(ev_tel["engine"], {
            "kv_peak_pct": 72.0, "decode_tps": 85.0, "cache_hit_ratio": 0.8, "queue_ms": 20.0, "compactions": 1,
        })
        self.assertIsNone(engine_telemetry({"volatile": {}}))

        ops = agentops.build(self.factory, pid=p.pid, context=False)
        self.assertEqual(ops["totals"]["timed"], 2)
        self.assertGreater(ops["totals"]["seconds_median"], 4.0)

    def test_FR_SYG1_AC_4_oversized_mcp_read_tools_stay_within_output_budget_and_paginate(self) -> None:
        from kernel.store import write_json

        p = self.new(title="Big contract")
        p.write("spec.json", {"title": "Big", "summary": "Large spec", "requirements": []})
        reqs = []
        tasks = []
        nodes = []
        edges = []
        for i in range(1, 91):
            rid = f"R-{i}"
            crits = []
            for j in range(1, 5):
                cid = f"{rid}-AC-{j}"
                crits.append({"id": cid, "given": f"state {i}.{j} is active and initialized cleanly",
                              "when": f"request {i}.{j} executes with full payload data",
                              "then": f"response {i}.{j} returns persisted state and audit reference",
                              "check": {"kind": "test"}})
                nodes.append({"id": cid, "kind": "criterion", "short": cid, "state": "untested",
                              "layer": "contract", "cluster": "c1"})
            reqs.append({"id": rid, "statement": f"Requirement {i} validates and persists entities safely " * 2,
                         "provenance": "customer-confirmed", "decided_by": "owner", "acceptance": crits})
            tasks.append({"id": f"T-{i:03d}", "title": f"Implement requirement {i}",
                          "criteria": [c["id"] for c in crits], "depends_on": [],
                          "scope": {"write": [f"app/m{i}.py", f"tests/test_m{i}.py"]}})
            if i > 1:
                edges.append({"from": f"R-{i - 1}-AC-1", "to": f"{rid}-AC-1", "rel": "depends_on", "proposed": False})
        contract = {"schema": "gnomonfactory.contract/1", "contract": "big", "revision": "sha256:" + "a" * 64,
                    "requirements": reqs, "tasks": tasks}
        p.write("contract.json", contract)
        write_json(p.path("tasks.json"), {t["id"]: {"status": "pending", "rounds": []} for t in tasks})
        # Measure default outputs for rihma_plan, rihma_evidence, rihma_handoff, rihma_insights through MCP
        outs = {o["tool"]: o for o in context_surfaces.outputs(self.factory, p)}
        for name in ("rihma_plan", "rihma_evidence", "rihma_handoff", "rihma_insights"):
            self.assertLessEqual(outs[name]["tokens"], context_parts.OUTPUT_BUDGET, (name, outs[name]))

        srv = RihmaMCP(self.factory, person="Aino", persona="developer")
        p2 = call(srv, "rihma_plan", pid=p.pid, limit="5", offset="10")["result"]["structuredContent"]
        self.assertEqual([r["id"] for r in p2["contract"]["requirements"]], [f"R-{i}" for i in range(11, 16)])
        one = call(srv, "rihma_plan", pid=p.pid, requirement="R-42")["result"]["structuredContent"]
        self.assertEqual([r["id"] for r in one["contract"]["requirements"]], ["R-42"])
        ev = call(srv, "rihma_evidence", pid=p.pid, limit="10", offset="20")["result"]["structuredContent"]
        self.assertEqual(len(ev["criteria"]), 10)
        ho = call(srv, "rihma_handoff", pid=p.pid, limit="500", offset="0")["result"]["structuredContent"]
        self.assertLessEqual(len(ho["markdown"]), 500)
        self.assertIn("page", ho)
        ins = call(srv, "rihma_insights", pid=p.pid, limit="3", offset="0")["result"]["structuredContent"]
        if isinstance(ins.get("lens"), dict) and "questions" in ins["lens"]:
            self.assertLessEqual(len(ins["lens"]["questions"]), 3)

        from mcp.paginate import paginate_graph

        big_view = {
            "project": p.pid, "outcome": "answered", "mode": "contract",
            "counts": {"nodes": len(nodes), "edges": len(edges)},
            "clusters": [{"id": f"c{k}", "label": f"Cluster {k}", "size": 20, "tested": 0, "testable": 20,
                          "gap_score": 1.0, "why": "grouped"} for k in range(30)],
            "issues": [], "nodes": nodes[:200], "edges": edges[:200], "layers": ["contract"],
        }
        paged_g = paginate_graph(big_view)
        self.assertLessEqual(context_parts.tokens(len(json.dumps(paged_g, separators=(",", ":")))),
                             context_parts.OUTPUT_BUDGET)
        paged_slice = paginate_graph(big_view, limit="15", offset="30")
        self.assertEqual(len(paged_slice["nodes"]), 15)
        self.assertEqual(paged_slice["offset"], 30)


if __name__ == "__main__":
    unittest.main()
