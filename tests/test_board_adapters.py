"""Adapter security and write-path tests for FR-XBD1: REST SSRF/redaction, external_id/slug validation,
external_board_github (issues and project), board_sync_github (github_project), jira_write, and linear_write.
"""

from __future__ import annotations

import base64
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from kernel import board_sync_github, board_sync_rest, external_board_github  # noqa: E402
from kernel.board_sync_github import AdapterError  # noqa: E402


class RestTransportSecurityTest(unittest.TestCase):
    def test_jira_where_refuses_loopback_private_link_local_and_multicast(self):
        for bad in (
            "https://127.0.0.1:8443/browse/GAME",
            "https://169.254.169.254/browse/GAME",
            "https://localhost/browse/GAME",
            "https://[::1]/browse/GAME",
            "https://10.0.0.5/browse/GAME",
            "https://192.168.1.10/browse/GAME",
            "https://127.1/browse/GAME",
            "https://224.0.0.1/browse/GAME",
            "https://internal.local/browse/GAME",
            "https://user:pass@studio.example.net/browse/GAME",
        ):
            with self.assertRaises(AdapterError, msg=bad):
                board_sync_rest.jira_where(bad)
        self.assertEqual(board_sync_rest.jira_where("https://studio.example.net/browse/GAME"),
                         ("https://studio.example.net", "GAME"))

    def test_basic_auth_redacts_token_and_base64_header_value(self):
        token = "alice@example.com:super-secret-api-token"
        b64 = base64.b64encode(token.encode("utf-8")).decode("ascii")
        auth_val = "Basic " + b64
        with mock.patch.dict(board_sync_rest.HTTP, {
            "call": lambda m, u, h, b: (401, f"rejected {auth_val} and raw {b64} and {token}")
        }):
            with self.assertRaises(AdapterError) as ctx:
                board_sync_rest.request("GET", "https://studio.example.net/rest/api/2/search", token, auth="basic")
        msg = str(ctx.exception)
        self.assertNotIn(token, msg)
        self.assertNotIn(b64, msg)
        self.assertNotIn("super-secret-api-token", msg)
        self.assertIn("***", msg)

    def test_call_refuses_redirects_and_non_global_resolved_ips(self):
        # _NoRedirect returns None so redirects are never followed
        self.assertTrue(hasattr(board_sync_rest, "_NoRedirect"))
        nr = board_sync_rest._NoRedirect()
        self.assertIsNone(nr.redirect_request(None, None, 302, "Found", {}, "http://127.0.0.1/steal"))
        # _call refuses a hostname that resolves to a loopback/link-local IP without connecting
        fake_info = [(2, 1, 6, "", ("127.0.0.1", 443))]
        with mock.patch("socket.getaddrinfo", return_value=fake_info), \
                mock.patch("socket.create_connection", side_effect=AssertionError("must not connect")):
            status, text = board_sync_rest._call("GET", "https://rebind.example.net/rest/api/2/search", {}, None)
        self.assertEqual(status, 0)
        self.assertTrue(text)

    def test_call_uses_no_redirect_opener(self):
        seen_handlers = []

        def fake_build(*handlers):
            seen_handlers.extend(handlers)
            opener = mock.MagicMock()
            opener.open.side_effect = urllib.error.HTTPError(
                "https://studio.example.net/x", 302, "Found", {}, None)
            return opener

        with mock.patch.object(urllib.request, "build_opener", side_effect=fake_build):
            status, _ = board_sync_rest._call("GET", "https://studio.example.net/x", {}, None)
        self.assertEqual(status, 302)
        self.assertTrue(any(isinstance(h, board_sync_rest._NoRedirect) for h in seen_handlers), seen_handlers)


class ValidationAndAdaptersTest(unittest.TestCase):
    def test_slug_and_project_of_reject_leading_dash_and_traversal(self):
        for bad in ("-evil/repo", "../admin", "org/..", "org/-repo", "org/a..b", ".hidden/repo"):
            with self.assertRaises(AdapterError, msg=bad):
                board_sync_github.slug(bad)
        for bad in (
            "https://github.com/orgs/-evil/projects/1",
            "https://github.com/orgs/../projects/1",
            "https://github.com/orgs/a..b/projects/1",
            "https://github.com/orgs/studio/projects/1/extra",
        ):
            with self.assertRaises(AdapterError, msg=bad):
                board_sync_github.project_of(bad)
        self.assertEqual(board_sync_github.slug("https://github.com/studio-example/lantern.git"),
                         "studio-example/lantern")
        self.assertEqual(board_sync_github.project_of("https://github.com/orgs/studio-example/projects/7"),
                         ("studio-example", "7"))

    def test_external_id_traversal_and_flag_injection_rejected_everywhere(self):
        gh_calls = []
        http_calls = []
        with mock.patch.dict(board_sync_github.RUNNER, {"gh": lambda argv: (gh_calls.append(argv) or (0, ""))}), \
                mock.patch.dict(board_sync_rest.HTTP, {"call": lambda *a: (http_calls.append(a) or (200, "{}"))}):
            for bad in ("--repo=evil/repo", "../../orgs/victim/members", "1/comments", "-1", "abc"):
                ch = {"op": "status", "external_id": bad, "to_column": "done", "to_word": "closed"}
                with self.assertRaises(AdapterError, msg=f"gh:{bad}"):
                    board_sync_github.write({"kind": "github_issues", "address": "studio/lantern"}, ch, {})
                with self.assertRaises(AdapterError, msg=f"gh_api:{bad}"):
                    external_board_github.write({"kind": "github_api", "address": "studio/lantern"}, ch, "tok", {})
            for bad in ("../../myself", "GAME-1/../../x", "--flag", "not-a-key"):
                ch = {"op": "status", "external_id": bad, "to_column": "review", "to_word": "Review"}
                with self.assertRaises(AdapterError, msg=f"jira:{bad}"):
                    board_sync_rest.jira_write({"address": "https://studio.example.net/browse/GAME"}, ch, "tok")
        self.assertEqual(gh_calls, [])
        self.assertEqual(http_calls, [])

    def test_external_board_github_issues_and_project_read_and_write(self):
        calls = []

        def fake_http(method, url, headers, body):
            calls.append((method, url, json.loads(body.decode()) if body else None))
            if url.endswith("/issues?state=all&per_page=100"):
                return 200, json.dumps([
                    {"number": 1, "title": "GAME-1 Walk", "state": "open", "labels": [{"name": "doing"}],
                     "html_url": "https://github.com/studio/lantern/issues/1", "assignees": [{"login": "sam"}]},
                    {"number": 2, "title": "GAME-2 Closed with stale label", "state": "closed",
                     "labels": [{"name": "doing"}], "html_url": "https://github.com/studio/lantern/issues/2"},
                    {"number": 3, "title": "PR", "state": "open", "pull_request": {"url": "x"}},
                ])
            if method == "POST" and url.endswith("/repos/studio/lantern/issues"):
                return 201, json.dumps({"number": 12, "html_url": "https://github.com/studio/lantern/issues/12"})
            if method == "GET" and url.endswith("/repos/studio/lantern/issues/1"):
                return 200, json.dumps({"number": 1, "labels": [{"name": "doing"}, {"name": "art"}]})
            if url.endswith("/graphql"):
                payload = json.loads(body.decode())
                if "updateProjectV2ItemFieldValue" in payload["query"]:
                    return 200, json.dumps({"data": {"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": "PVTI_1"}}}})
                return 200, json.dumps({"data": {"organization": {"projectV2": {
                    "id": "PVT_1",
                    "field": {"id": "F_1", "options": [{"id": "O_1", "name": "Done"}]},
                    "items": {"nodes": [{"id": "PVTI_1", "fieldValueByName": {"name": "In Progress"},
                                         "content": {"number": 5, "title": "Shader", "url": "https://github.com/o/r/issues/5"}}]},
                }}}})
            return 200, "{}"

        link_iss = {"kind": "github_api", "address": "studio/lantern"}
        link_proj = {"kind": "github_api", "address": "https://github.com/orgs/studio/projects/3"}
        smap = {"doing": "in_progress", "review": "review"}
        with mock.patch.dict(board_sync_rest.HTTP, {"call": fake_http}):
            items = external_board_github.read(link_iss, "tok", smap)
            self.assertEqual([(i["id"], i["status"]) for i in items], [("1", "doing"), ("2", "closed")])
            ch_create = {"op": "create", "title": "GAME-9 New"}
            said = external_board_github.write(link_iss, ch_create, "tok", smap)
            self.assertIn("#12", said)
            self.assertEqual(ch_create["created"]["id"], "12")
            said = external_board_github.write(
                link_iss, {"op": "status", "external_id": "1", "to_column": "review", "to_word": "review"}, "tok", smap)
            self.assertIn("labelled review", said)
            patch_body = next(b for m, u, b in calls if m == "PATCH")
            self.assertEqual(sorted(patch_body["labels"]), ["art", "review"])
            p_items = external_board_github.read(link_proj, "tok", smap)
            self.assertEqual([(i["id"], i["status"]) for i in p_items], [("PVTI_1", "in progress")])
            said = external_board_github.write(
                link_proj, {"op": "status", "external_id": "PVTI_1", "to_column": "done", "to_word": "Done"}, "tok", smap)
            self.assertEqual(said, "moved to Done")

    def test_github_project_read_and_write_via_gh(self):
        calls = []

        def fake_gh(argv):
            calls.append(argv)
            if argv[1:3] == ["project", "item-list"]:
                return 0, json.dumps({"items": [{"id": "PVTI_7", "title": "UI polish", "status": "In Progress",
                                                 "content": {"number": 8, "url": "https://github.com/o/r/issues/8"}}]})
            if argv[1:3] == ["project", "view"]:
                return 0, json.dumps({"id": "PVT_9"})
            if argv[1:3] == ["project", "field-list"]:
                return 0, json.dumps({"fields": [{"id": "F_9", "name": "Status",
                                                  "options": [{"id": "O_2", "name": "Done"}]}]})
            return 0, ""

        link = {"kind": "github_project", "address": "https://github.com/orgs/studio-example/projects/4"}
        with mock.patch.dict(board_sync_github.RUNNER, {"gh": fake_gh}):
            items = board_sync_github.read(link, {})
            self.assertEqual(items[0]["id"], "PVTI_7")
            said = board_sync_github.write(
                link, {"op": "status", "external_id": "PVTI_7", "to_column": "done", "to_word": "Done"}, {})
            self.assertEqual(said, "moved to Done")
        edit = next(a for a in calls if a[1:3] == ["project", "item-edit"])
        self.assertIn("PVTI_7", edit)

    def test_jira_write_and_linear_write_create_and_move(self):
        calls = []

        def fake_http(method, url, headers, body):
            payload = json.loads(body.decode()) if body else None
            calls.append((method, url, payload))
            if url.endswith("/rest/api/2/issue") and method == "POST":
                return 201, json.dumps({"key": "GAME-99"})
            if url.endswith("/issue/GAME-2/transitions") and method == "GET":
                return 200, json.dumps({"transitions": [{"id": "41", "to": {"name": "Review"}}]})
            if url.endswith("/issue/GAME-2/transitions") and method == "POST":
                return 204, ""
            if "linear.app" in url:
                q = payload["query"]
                if "issueCreate" in q:
                    return 200, json.dumps({"data": {"issueCreate": {
                        "success": True, "issue": {"id": "L99", "identifier": "GAME-99",
                                                   "url": "https://linear.app/studio/issue/GAME-99"}}}})
                if "issueUpdate" in q:
                    return 200, json.dumps({"data": {"issueUpdate": {"success": True}}})
                return 200, json.dumps({"data": {"teams": {"nodes": [{"id": "t1", "states": {"nodes": [
                    {"id": "s1", "name": "Todo"}, {"id": "s2", "name": "Review"}]}, "issues": {"nodes": []}}]}}})
            return 404, "not found"

        with mock.patch.dict(board_sync_rest.HTTP, {"call": fake_http}):
            jira_link = {"address": "https://studio.example.net/browse/GAME"}
            jc = {"op": "create", "title": "Save slots"}
            self.assertEqual(board_sync_rest.jira_write(jira_link, jc, "tok"), "created GAME-99")
            self.assertEqual(jc["created"]["id"], "GAME-99")
            self.assertEqual(board_sync_rest.jira_write(
                jira_link, {"op": "status", "external_id": "GAME-2", "to_word": "Review"}, "tok"),
                "GAME-2 moved to Review")

            lin_link = {"address": "https://linear.app/studio/team/GAME"}
            lc = {"op": "create", "title": "Save slots", "to_word": "Todo"}
            self.assertEqual(board_sync_rest.linear_write(lin_link, lc, "tok"), "created in Linear")
            self.assertEqual(lc["created"]["id"], "L99")
            self.assertEqual(board_sync_rest.linear_write(
                lin_link, {"op": "status", "external_id": "L1", "to_word": "Review"}, "tok"), "moved to Review")


if __name__ == "__main__":
    unittest.main()
