import json
import os
import tempfile
import unittest

from api_tester.client import ApiResponse
from api_tester.history import (MAX_HISTORY, export_response, load_history, mask_headers, mask_secret,
                                mask_url, save_entry)


class TestMasking(unittest.TestCase):
    def test_bearer_token_masked(self):
        self.assertEqual(mask_secret("Bearer abcdef123456"), "Bearer abcd****")

    def test_short_value_fully_masked(self):
        self.assertEqual(mask_secret("abc"), "****")

    def test_only_secret_headers_masked(self):
        masked = mask_headers({"Authorization": "Bearer supersecret", "Accept": "application/json",
                               "X-API-Key": "key-123456"})
        self.assertNotIn("supersecret", masked["Authorization"])
        self.assertEqual(masked["Accept"], "application/json")
        self.assertEqual(masked["X-API-Key"], "key-****")


class TestMaskUrl(unittest.TestCase):
    def test_secret_parameter_masked_and_others_kept(self):
        self.assertEqual(mask_url("https://x.com/a?city=Manila&api_key=abc123&Token=z"),
                         "https://x.com/a?city=Manila&api_key=****&Token=****")

    def test_login_in_url_masked(self):
        self.assertEqual(mask_url("https://user:pass@x.com/a"), "https://****@x.com/a")

    def test_normal_url_unchanged(self):
        url = "https://x.com:8443/a?q=1&flag#top"
        self.assertEqual(mask_url(url), url)


class TestHistoryFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "history.json")
        self.response = ApiResponse(method="GET", url="https://example.com", ok=True, status_code=200,
                                    body='{"a": 1}', elapsed_ms=12.5)

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_load(self):
        save_entry(self.response, {"Authorization": "Bearer secret-token"}, "PASS", path=self.path)
        history = load_history(self.path)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["status"], 200)
        self.assertEqual(history[0]["verdict"], "PASS")
        with open(self.path, encoding="utf-8") as fh:
            self.assertNotIn("secret-token", fh.read())

    def test_url_secret_not_written_to_history_or_export(self):
        self.response.url = "https://example.com/?api_key=topsecret"
        self.response.error = f"Request failed: {self.response.url}"
        out = os.path.join(self.tmp.name, "out.json")
        save_entry(self.response, path=self.path)
        export_response(self.response, out)
        for path in (self.path, out):
            with open(path, encoding="utf-8") as fh:
                self.assertNotIn("topsecret", fh.read())

    def test_history_is_capped(self):
        for _ in range(MAX_HISTORY + 5):
            save_entry(self.response, path=self.path)
        self.assertEqual(len(load_history(self.path)), MAX_HISTORY)

    def test_missing_or_corrupt_file_gives_empty_history(self):
        self.assertEqual(load_history(self.path), [])
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("not json")
        self.assertEqual(load_history(self.path), [])

    def test_export_response(self):
        out = os.path.join(self.tmp.name, "out.json")
        export_response(self.response, out)
        with open(out, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["status"], 200)
        self.assertEqual(data["body"], '{"a": 1}')


if __name__ == "__main__":
    unittest.main()
