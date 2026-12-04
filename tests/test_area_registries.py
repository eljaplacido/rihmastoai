"""The build areas' registries (build 2026-12-02, C17-C24): the area tables, their hooks and the marked blocks.

Seven areas (mch, dev, run, cld, ins, rev, conn) are built side by side. Each adds its commands, routes, persona
needs, parity rows, MCP tools, token kinds, intake calls and machine parts only in its own marked block of the shared
files, so their branches merge without conflicts. This test holds that structure:

- every module an area table names imports, and no area is named twice;
- the intake door's paths and the token kinds' prefixes are unique;
- every file keeps each area's block, opened and closed once, in place;
- the hooks carry an area's entries into the cockpit's routes, NEEDS, parity, the command line and MCP;
- what the areas did not add is what it was before the build (``BASE``: fingerprints taken at f9b9afbf, taken again
  once wave 3 and pass 4 were merged in). When a change outside the area tables adds a route, a NEEDS entry, a
  parity row or an MCP tool on purpose, the integrator records the new fingerprint here
  (``python -m tests.test_area_registries --fingerprint``).
"""

import hashlib
import importlib
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

REPO = Path(__file__).resolve().parent.parent
AREAS = ("mch", "dev", "run", "cld", "ins", "rev", "conn")
BASE = {"routes": "a10f24d994ae9e5f", "unlocked": "acbef9d24d4012d6", "needs": "0e6c854e7e089f50",
        "reads": "51f01796ee65b150", "chat": "b040d035b3ffb2b6", "cli_routes": "4b7c5901ea6fe31e",
        "cli_why_not": "591c22dc2ba8408f", "tools": "57bd60e58615ee52", "write_routes": "c7eee8228b6c8999"}
ALL = AREAS
BLOCKS = {     # file -> the areas whose block it holds (the plan's section 3.1 and C23)
    "kernel/cli_areas.py": ("mch", "dev", "run", "cld", "ins", "rev"),
    "kernel/parity_areas.py": ALL, "cockpit/solo_routes_areas.py": ALL, "cockpit/area_routes.py": ALL,
    "mcp/area_tools.py": ALL, "kernel/machine_parts.py": ("mch", "dev", "conn"),
    "kernel/scoped_tokens.py": ("dev", "ins"), "kernel/intake_door.py": ("dev", "ins"),
    "kernel/assistant_chain.py": ("mch", "cld", "rev", "run", "conn", "dev", "ins"),
    "kernel/assistant_ops.py": ALL, "kernel/control_pages.py": ALL, "kernel/scope_table.py": ALL,
    "kernel/scope_sources.py": ALL, "kernel/checks/__init__.py": ("mch", "run"), "kernel/devtrace.py": ALL,
    "cockpit/static/words.js": ALL, "cockpit/static/core.js": ("dev", "cld", "rev"),
    "cockpit/static/capsules.js": ("dev", "cld", "rev"), "cockpit/static/index.html": ("dev", "run", "cld", "ins",
                                                                                         "rev", "conn"),
    "cockpit/static/screens.js": ("mch", "conn", "rev"),
    "tests/test_access.py": ALL, "tests/test_brief_ln.py": ALL, "tests/test_parity.py": ALL,
    "docs/guides/machines-and-asks.md": ALL, "docs/README.md": ALL, "docs/mcp.md": ALL, "docs/cockpit.md": ALL,
    "docs/guides/access.md": ALL, "CHANGELOG.md": ALL, "docs/guides/destinations.md": ("run", "conn"),
    "docs/guides/health.md": ("run", "conn"), "docs/guides/agent-swarm.md": ("dev", "cld"),
}
MARK = re.compile(r"^\s*(?:#|//|<!--) (>>>|<<<) ([a-z]+)\b", re.MULTILINE)


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value).encode("utf-8")).hexdigest()[:16]


def fingerprint() -> dict:
    """What the registries hold beyond the areas' own entries, as short digests."""
    from cockpit import area_routes, server, solo_routes, solo_routes_areas
    from kernel import parity, parity_areas

    mcp = importlib.import_module("mcp.server")
    added = importlib.import_module("mcp.area_tools").ADDED
    names = {r[2] for r in area_routes.ROUTES}
    parts = {
        "routes": [[m, p.pattern, n] for m, p, n in server.ROUTES if n not in names],
        "unlocked": sorted(server.UNLOCKED - area_routes.UNLOCKED),
        "needs": sorted(set(solo_routes.NEEDS) - set(solo_routes_areas.NEEDS)),
        "reads": sorted(set(parity.READS) - parity_areas.READS),
        "chat": sorted([k, *v] for k, v in parity.CHAT.items() if k not in parity_areas.CHAT),
        "cli_routes": sorted((k, v) for k, v in parity.CLI_ROUTES.items() if k not in parity_areas.CLI_ROUTES),
        "cli_why_not": sorted(set(parity.CLI_WHY_NOT) - set(parity_areas.CLI_WHY_NOT)),
        "tools": sorted(set(mcp.TOOLS) - set(added["tools"])),
        "write_routes": sorted((k, v) for k, v in mcp.WRITE_ROUTES.items() if k not in added["write_routes"]),
    }
    return {k: _digest(v) for k, v in parts.items()}


class TablesTest(unittest.TestCase):
    def test_build_areas_every_named_module_imports_and_no_area_is_named_twice(self):
        from cockpit import area_routes
        from kernel import cli_areas

        tools = importlib.import_module("mcp.area_tools")
        for table in (cli_areas.MODULES, [m for m, _ in area_routes.AREAS], tools.MODULES):
            self.assertEqual(len(table), len(set(table)), table)
        for module in cli_areas.modules():
            self.assertTrue(callable(module.add_parsers) and callable(module.handlers), module)
        for name, mixin in area_routes.AREAS:
            self.assertTrue(isinstance(getattr(importlib.import_module(name), mixin), type), name)
        for name in tools.MODULES:
            self.assertTrue(callable(importlib.import_module(name).register), name)

    def test_build_areas_the_doors_paths_and_the_token_kinds_are_unique(self):
        from kernel import intake_door, scoped_tokens

        for path, call in intake_door.CALLS.items():
            self.assertTrue(path.startswith("/i/v1/"), path)
            self.assertIn(call.kind, scoped_tokens.KINDS, path)
            self.assertLessEqual(call.max_body, intake_door.MAX_BODY, path)
        prefixes = [k.prefix for k in scoped_tokens.KINDS.values()]
        self.assertEqual(len(prefixes), len(set(prefixes)))
        self.assertFalse(any(p.startswith("/in/") for p in intake_door.CALLS), "/in/ is never added (C6)")

    def test_build_areas_what_the_areas_did_not_add_is_what_it_was_before_the_build(self):
        self.assertEqual(fingerprint(), BASE)


class BlocksTest(unittest.TestCase):
    def test_build_areas_every_file_keeps_each_areas_block_once_opened_and_closed(self):
        for rel, keys in BLOCKS.items():
            text = (REPO / rel).read_text(encoding="utf-8")
            marks = [(m.group(1), m.group(2)) for m in MARK.finditer(text)]
            opened: list[str] = []
            for way, key in marks:
                if way == ">>>":
                    self.assertEqual(opened, [], f"{rel}: block {key} opens inside block {opened}")
                    opened.append(key)
                else:
                    self.assertEqual(opened, [key], f"{rel}: block {key} closes without its opening")
                    opened.clear()
            self.assertEqual(opened, [], f"{rel}: block {opened} is never closed")
            ours = [key for way, key in marks if way == ">>>" and key in AREAS]
            self.assertEqual(sorted(set(ours)), sorted(keys), rel)
            for key in keys:
                self.assertGreaterEqual(ours.count(key), 1, (rel, key))

    def test_build_areas_the_assistant_chain_slots_are_where_the_plan_puts_them(self):
        text = (REPO / "kernel" / "assistant_chain.py").read_text(encoding="utf-8")
        order = re.findall(r"# >>> ([a-z]+):", text)
        self.assertEqual(order, ["mch", "cld", "rev", "run", "conn", "ins", "dev"])   # insights_q comes before sync_plan
        at = {name: text.index("lambda: " + name) for name in ("archived_state.answer", "upstream_q.answer",
                                                                "do_q.answer", "sync_plan(factory", "insights_q.answer")}
        slot = {key: text.index(f"# >>> {key}:") for key in AREAS}
        self.assertTrue(at["archived_state.answer"] < slot["mch"] < at["upstream_q.answer"])
        self.assertTrue(at["upstream_q.answer"] < slot["cld"] < slot["rev"] < slot["run"] < slot["conn"]
                        < at["do_q.answer"])
        self.assertTrue(slot["dev"] < at["sync_plan(factory"] and slot["ins"] < at["insights_q.answer"])


# An area's entries reach every registry through the hooks: stub area tables are put in place before the cockpit,
# the command line and the MCP server are imported, in a fresh interpreter.
PROBE = r"""
import json, sys, types
sys.path.insert(0, ".")
def stub(name, **attrs):
    m = types.ModuleType(name); m.__dict__.update(attrs); sys.modules[name] = m; return m
class StubRoutes:
    def post_stub_thing(self, body, **_):
        return 200, {"ok": True}
stub("stub_area_routes", ROUTES=[("POST", r"/api/stub/thing", "post_stub_thing")], UNLOCKED={"post_stub_thing"},
     StubRoutes=StubRoutes)
import cockpit.area_routes as ar
ar.AREAS.append(("stub_area_routes", "StubRoutes"))
ar.ROUTES, ar.UNLOCKED, ar.MIXINS = ar._load()
import kernel.parity_areas as pa
pa.READS.add("stub_card"); pa.CHAT["stub_do"] = ("op", "stub_op"); pa.CLI_ROUTES["stub do"] = "post_stub_thing"
import cockpit.solo_routes_areas as sa
sa.NEEDS["post_stub_thing"] = sa.fixed("developer", "it")
def add_parsers(sub):
    p = sub.add_parser("stub", help="a stub area"); p.add_argument("--x")
stub("kernel.stub_cli", add_parsers=add_parsers, handlers=lambda out, say: {"stub": lambda f, a: out({"x": a.x})})
import kernel.cli_areas as ca
ca.MODULES.append("stub_cli")
def register(ns):
    ns["TOOLS"]["rihma_stub"] = {"description": "stub", "params": {}}
    ns["WRITE_ROUTES"]["rihma_stub"] = "post_stub_thing"
stub("mcp.stub_tools", register=register)
import mcp.area_tools as at
at.MODULES.append("mcp.stub_tools")
from cockpit import server, solo_routes
from kernel import parity, cli
import mcp.server as ms
print(json.dumps({
    "route": [n for _, _, n in server.ROUTES][-1], "unlocked": "post_stub_thing" in server.UNLOCKED,
    "mixin": issubclass(server.Api, StubRoutes), "needs": solo_routes.NEEDS["post_stub_thing"](None, {}, {}),
    "parity": ["stub_card" in parity.READS, parity.CHAT.get("stub_do"), parity.CLI_ROUTES.get("stub do")],
    "cli": ["stub" in cli.CAPABILITY, cli.build_parser().parse_args(["stub", "--x", "1"]).x],
    "mcp": ["rihma_stub" in ms.TOOLS, ms.WRITE_ROUTES.get("rihma_stub"), at.ADDED["tools"]]}))   # with the areas'
"""


class HooksTest(unittest.TestCase):
    def test_build_areas_the_hooks_carry_an_areas_entries_into_every_registry(self):
        importlib.import_module("mcp.server")
        real = importlib.import_module("mcp.area_tools").ADDED["tools"]     # the areas' own tools, as merged
        run = subprocess.run([sys.executable, "-c", PROBE], cwd=REPO, capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stderr[-3000:])
        got = json.loads(run.stdout.strip().splitlines()[-1])
        self.assertEqual(got, {"route": "post_stub_thing", "unlocked": True, "mixin": True,
                               "needs": ["developer", "it"], "parity": [True, ["op", "stub_op"], "post_stub_thing"],
                               "cli": [True, "1"], "mcp": [True, "post_stub_thing", sorted([*real, "rihma_stub"])]})

    def test_build_areas_a_machines_parts_are_cleaned_and_a_provider_that_cannot_read_is_not_measured(self):
        from kernel import machine_parts

        def good(factory, m):
            return [{"key": "copy", "label": "Holds", "value": "shop", "tone": "good", "href": "#/p/shop/overview"},
                    {"key": "odd", "label": "Odd", "tone": "purple", "href": "javascript:alert(1)"},
                    {"label": "no key"}]

        def broken(factory, m):
            raise OSError("its record could not be read")

        def buggy(factory, m):
            return [{"key": k} for k in m["copies"].items()]       # a row without the field: AttributeError

        before = list(machine_parts.PROVIDERS)
        self.addCleanup(machine_parts.PROVIDERS.__setitem__, slice(None), before)
        self.assertEqual(machine_parts.rows(None, [{"name": "laptop"}]), [{"name": "laptop", "parts": []}])
        machine_parts.PROVIDERS[:] = [("mch", good), ("conn", broken)]
        parts = machine_parts.rows(None, [{"name": "laptop"}])[0]["parts"]
        self.assertEqual(parts[0], {"key": "mch:copy", "label": "Holds", "value": "shop", "tone": "good",
                                    "href": "#/p/shop/overview"})
        self.assertEqual((parts[1]["tone"], parts[1]["href"]), ("neutral", None))
        self.assertEqual(len(parts), 3)
        self.assertEqual((parts[2]["key"], parts[2]["value"][:12]), ("conn:unread", "not measured"))
        machine_parts.PROVIDERS[:] = [("dev", buggy), ("mch", good)]
        parts = machine_parts.rows(None, [{"name": "laptop", "copies": None}])[0]["parts"]
        self.assertEqual((parts[0]["key"], parts[0]["value"][:12]), ("dev:unread", "not measured"))
        self.assertEqual(parts[1]["key"], "mch:copy", "the other areas still say theirs")


class MergeUiMapTest(unittest.TestCase):
    """tools/merge_ui_map.py, the integrator's merge of the cockpit's map (C24)."""

    def tool(self):
        sys.path.insert(0, str(REPO / "tools"))
        self.addCleanup(sys.path.remove, str(REPO / "tools"))
        return importlib.import_module("merge_ui_map")

    def test_build_areas_the_maps_merge_is_a_union_by_id_in_order_and_refuses_two_texts_for_one_id(self):
        m = self.tool()
        a, b, c, x = ({"id": i, "label": i.upper()} for i in "abcx")
        ours = {"_comment": "map", "views": [a], "controls": [a, b]}
        theirs = {"_comment": "map", "views": [a], "controls": [a, x, b, c]}
        out, notes = m.merge(ours, theirs)
        self.assertEqual([e["id"] for e in out["controls"]], ["a", "x", "b", "c"])
        self.assertEqual(notes, ["controls x added", "controls c added"])
        changed = {**theirs, "controls": [{"id": "a", "label": "other"}]}
        with self.assertRaises(m.MergeRefused):
            m.merge(ours, changed)
        out, _ = m.merge(ours, changed, base=ours)
        self.assertEqual(out["controls"][0]["label"], "other", "only theirs changed it: theirs wins")
        out, _ = m.merge(changed, ours, base=ours)
        self.assertEqual(out["controls"][0]["label"], "other", "only ours changed it: ours stays")
        with self.assertRaises(m.MergeRefused):
            m.merge({"views": [a, a], "controls": []}, theirs)
        real = json.loads((REPO / "cockpit" / "ui_map.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(m.dump(real)), real)
        self.assertEqual(m.merge(real, real)[0], real)


if __name__ == "__main__":
    if "--fingerprint" in sys.argv:
        print(json.dumps(fingerprint()))
    else:
        unittest.main()
