"""The MCP server export package of a delivered small capability (FR-OUT8): built from the release's pack and
declaration, the same records giving the same bytes, with no secret in it."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_small_capabilities import KEY, RESULTS_KEY, TOKEN, CapabilityCase  # noqa: E402

from kernel import faces, faces_output, outputs  # noqa: E402
from kernel import output_builders as ob

DEV = ("Mallory Example", "developer")


class PackageTest(CapabilityCase):
    def test_FR_OUT8_AC_1_the_mcp_package_holds_the_pack_the_declaration_the_client_config_a_readme_and_smoke(self):
        files = faces_output.output_files(self.project, self.release, "mcp_server")
        self.assertEqual(sorted(files), ["README.md", "capability-pack.json", "mcp.json", "runtime.json", "smoke.json"])
        config = json.loads(files["mcp.json"])["mcpServers"]["shipment-digest"]
        self.assertEqual(config, {"command": "rihmasto", "args": ["capability", "serve", self.project.pid, "--face",
                                                                  "mcp", "--release", "1"]})
        self.assertIn("`count_failures`: read", files["README.md"])
        self.assertIn("`DIGEST_HOOK_SECRET`", files["README.md"])                    # named, never its value
        smoke = json.loads(files["smoke.json"])
        self.assertEqual((smoke["face"]["method"], smoke["face"]["path"], smoke["face"]["call"]["method"]),
                         ("POST", "/mcp", "initialize"))                             # the MCP face's first call
        self.assertIn("pack", smoke)
        self.assertEqual(json.loads(files["runtime.json"])["name"], "shipment-digest")
        self.assertEqual(faces_output.output_files(self.project, self.release, "mcp_server"), files)   # same bytes
        for secret in (KEY, RESULTS_KEY, TOKEN):
            self.assertFalse(any(secret in text for text in files.values()), secret)
        self.assertEqual(faces_output.output_files(self.project, self.release, "embed"), {})     # not this module's

    def test_FR_OUT8_AC_3_the_outputs_list_the_mcp_server_as_available_and_build_it(self):
        self.assertIs(ob.face_hook(), faces.output_files)
        outputs.choose(self.project, ["mcp_server"], person=DEV[0], persona=DEV[1])
        row = {t["id"]: t for t in outputs.view(self.project)["targets"]}["mcp_server"]
        self.assertEqual((row["status"], row["ready"]), ("available", True))
        built = outputs.build(self.project, ["mcp_server"], self.tmp / "out", person=DEV[0], persona=DEV[1])
        self.assertEqual(built["outputs"][0]["state"], "built")


class NotReadyTest(FactoryTestCase):
    def test_FR_OUT8_AC_2_a_project_with_no_release_or_no_mcp_face_is_not_ready_with_the_reason(self):
        p = self.new()
        with self.assertRaises(ob.NotReady) as caught:
            faces_output.output_files(p, None, "mcp_server")
        self.assertIn("no release yet", str(caught.exception))
        from unittest import mock

        pack = {"runtime": {"declared": False, "problems": ["app/runtime.json is missing"]}}
        with mock.patch.object(faces_output, "_pack", return_value=pack), self.assertRaises(ob.NotReady) as caught:
            faces_output.output_files(p, {"release": 1, "revision": "abc"}, "mcp_server")
        self.assertIn("declares no runtime", str(caught.exception))
        self.assertIn("app/runtime.json is missing", str(caught.exception))
        pack = {"runtime": {"declared": True, "name": "x", "faces": ["http"]}}
        with mock.patch.object(faces_output, "_pack", return_value=pack), self.assertRaises(ob.NotReady) as caught:
            faces_output.output_files(p, {"release": 1, "revision": "abc"}, "mcp_server")
        self.assertIn("offers no MCP face", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
