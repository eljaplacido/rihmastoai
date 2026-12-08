"""A record that is no longer there is said as such, never as a bug of the cockpit.

A stale tab or a second click asks for a finding, a feed or a suggestion that is gone: the kernel says "no ...",
and the cockpit answers 404 with those words and opens no incident. A body nested too deep to read is a 400, and
the Telegram door checks its secret before it looks anything up, so no answer tells of a project or of a folder.
"""

from __future__ import annotations

import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_cockpit import CockpitTestCase  # noqa: E402

from cockpit import server as cockpit  # noqa: E402

IT = {"person": "Aino", "persona": "it"}


class StaleIdTest(CockpitTestCase):
    def test_an_id_the_kernel_does_not_know_is_a_404_in_its_words_and_opens_no_incident(self) -> None:
        p = self.new()
        for method, path, body in (("POST", "/api/insight-feeds/IF-9/stop", IT),
                                   ("POST", "/api/notify/channels/SUB-999/test", IT),
                                   ("POST", f"/api/projects/{p.pid}/gnomon-posture/propose", {"suggestion": "nope", **IT}),
                                   ("GET", "/api/projects/gone-project/evals", None)):
            status, out, _ = self.call(method, path, body)
            with self.subTest(path=path):
                self.assertEqual(status, 404, out)
                self.assertTrue(out["error"].startswith("no "), out)
                self.assertNotIn("incident", out)

    def test_a_missing_key_in_the_code_is_still_a_bug_and_not_a_404(self) -> None:
        self.assertFalse(cockpit._unknown_id(KeyError("title")))
        self.assertFalse(cockpit._unknown_id(KeyError("no")))
        self.assertTrue(cockpit._unknown_id(KeyError("no insight feed IF-9")))

    def test_a_body_nested_too_deep_is_refused_and_answered(self) -> None:
        req = urllib.request.Request(self.origin + "/api/insight-feeds/IF-9/stop", data=b"[" * 100000, method="POST",
                                     headers={"Content-Type": "application/json", "Origin": self.origin,
                                              "Authorization": f"Bearer {self.token}"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=10)
        with caught.exception as answer:
            self.assertEqual((answer.code, json.loads(answer.read())["error"]), (400, "the body is not valid JSON"))

    def test_the_telegram_door_checks_its_secret_first_and_names_no_folder(self) -> None:
        for pid in ("nosuch", self.new().pid, "../../x"):
            req = urllib.request.Request(self.server.origin + "/t/webhook/" + pid, data=b"{}", method="POST",
                                         headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(req, timeout=10)
            with caught.exception as answer:
                body = answer.read().decode("utf-8")
            with self.subTest(pid=pid):
                self.assertEqual(caught.exception.code, 403, body)
                self.assertNotIn(str(self.tmp.name), body)
                self.assertNotIn("projects", body)


if __name__ == "__main__":
    unittest.main()
