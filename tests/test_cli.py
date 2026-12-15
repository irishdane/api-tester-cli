import io
import os
import tempfile
import unittest
from unittest.mock import patch

from rich.console import Console

from api_tester.cli import (build_headers, env_token, parse_header, parse_json_body, resolve_method_url,
                            run_request)
from api_tester.client import ApiResponse
from api_tester.validator import FAIL, PASS


class TestHelpers(unittest.TestCase):
    def test_parse_header(self):
        self.assertEqual(parse_header("X-Test:  hello "), ("X-Test", "hello"))
        self.assertEqual(parse_header("Authorization: Bearer a:b"), ("Authorization", "Bearer a:b"))

    def test_parse_header_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            parse_header("no colon here")
        with self.assertRaises(ValueError):
            parse_header(": value")

    def test_parse_json_body(self):
        self.assertEqual(parse_json_body('{"a": 1}'), {"a": 1})
        self.assertIsNone(parse_json_body("  "))
        with self.assertRaises(ValueError):
            parse_json_body("{bad")

    def test_build_headers_adds_token(self):
        headers = build_headers(["X-Test: 1"], "abc")
        self.assertEqual(headers["X-Test"], "1")
        self.assertEqual(headers["Authorization"], "Bearer abc")

    def test_url_only_means_get(self):
        self.assertEqual(resolve_method_url("https://x.com", None), ("GET", "https://x.com"))
        self.assertEqual(resolve_method_url("post", "https://x.com"), ("POST", "https://x.com"))


class TestEnvToken(unittest.TestCase):
    ENV = {"API_TESTER_TOKEN": "abc", "API_TESTER_TOKEN_HOST": "api.github.com"}

    def test_sent_only_to_its_own_host_over_https(self):
        with patch.dict(os.environ, self.ENV):
            self.assertEqual(env_token("https://api.github.com/user"), "abc")
            self.assertIsNone(env_token("http://api.github.com/user"))
            self.assertIsNone(env_token("https://example.com"))
            self.assertIsNone(env_token("https://api.github.com.evil.com"))

    def test_not_sent_without_a_host(self):
        with patch.dict(os.environ, {"API_TESTER_TOKEN": "abc", "API_TESTER_TOKEN_HOST": ""}):
            self.assertIsNone(env_token("https://api.github.com/user"))


class TestRunRequest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.history = os.path.join(self.tmp.name, "h.json")
        self.output = io.StringIO()
        self.console = Console(file=self.output, width=100, color_system=None)

    def tearDown(self):
        self.tmp.cleanup()

    @patch("api_tester.cli.send_request")
    def test_end_to_end_with_mocked_api(self, mock_send):
        mock_send.return_value = ApiResponse(
            method="GET", url="https://example.com/posts/1", ok=True, status_code=200, reason="OK",
            headers={"Content-Type": "application/json"}, body='{"title": "hello"}', elapsed_ms=42.0,
        )
        _, validation = run_request(self.console, "GET", "https://example.com/posts/1", {},
                                    history_path=self.history)
        text = self.output.getvalue()
        self.assertEqual(validation.verdict, PASS)
        self.assertIn("200 OK", text)
        self.assertIn('"title": "hello"', text)
        self.assertTrue(os.path.exists(self.history))

    @patch("api_tester.cli.send_request")
    def test_network_error_is_shown(self, mock_send):
        mock_send.return_value = ApiResponse(method="GET", url="https://example.com", ok=False,
                                             error="Request timed out after 10 seconds.")
        _, validation = run_request(self.console, "GET", "https://example.com", {}, history_path=self.history)
        self.assertEqual(validation.verdict, FAIL)
        self.assertIn("timed out", self.output.getvalue())


if __name__ == "__main__":
    unittest.main()
