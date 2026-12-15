import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from rich.console import Console

from api_tester.cli import main, run_suite_file
from api_tester.client import ApiResponse
from api_tester.suite import EndpointCheck, Suite, SuiteError, get_field, load_suite, run_suite

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")


def reply(status=200, body='{"id": 1, "user": {"city": "Manila"}}', ms=50.0):
    return ApiResponse(method="GET", url="https://x.com", ok=True, status_code=status, body=body, elapsed_ms=ms,
                       headers={"Content-Type": "application/json"})


class SuiteFileCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "suite.json")

    def write(self, data):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))
        return self.path


class TestLoadSuite(SuiteFileCase):
    def test_examples_are_valid(self):
        for name in ("demo_suite.json", "failing_suite.json"):
            self.assertTrue(load_suite(os.path.join(EXAMPLES, name)).checks)

    def test_base_url_and_path_are_joined(self):
        suite = load_suite(self.write({"base_url": "https://x.com/", "tests": [
            {"path": "/a", "expect": {"status": 200}}]}))
        self.assertEqual(suite.checks[0].url, "https://x.com/a")
        self.assertEqual(suite.checks[0].method, "GET")

    def test_token_comes_from_environment(self):
        data = {"tests": [{"url": "https://x.com", "headers": {"Authorization": "Bearer ${SUITE_TOKEN}"},
                           "expect": {"status": 200}}]}
        with patch.dict(os.environ, {"SUITE_TOKEN": "abc"}):
            self.assertEqual(load_suite(self.write(data)).checks[0].headers["Authorization"], "Bearer abc")
        with self.assertRaisesRegex(SuiteError, "SUITE_TOKEN is not set"):
            load_suite(self.path)

    def test_mistakes_are_explained(self):
        def one(**test):
            return {"tests": [test]}
        cases = [
            ("{bad", "not valid JSON"),
            ({"tests": []}, "at least one test"),
            (one(url="x.com", expect={"status": 200}), "must start with"),
            (one(url="https://x.com"), "at least one expected result"),
            (one(url="https://x.com", expect={"staus": 200}), "unknown 'expect' key staus"),
            (one(url="https://x.com", expect={"status": "200"}), "whole number"),
            (one(url="https://x.com", expect={"has": "id"}), "list of field names"),
            (one(url="https://x.com", method="FETCH", expect={"status": 200}), "unsupported method"),
        ]
        for data, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(SuiteError, message):
                load_suite(self.write(data))

    def test_missing_file(self):
        with self.assertRaisesRegex(SuiteError, "Could not open"):
            load_suite(self.path)


class TestRunSuite(unittest.TestCase):
    def outcome(self, expect, response=None):
        suite = Suite("demo", [EndpointCheck("one", "GET", "https://x.com", expect)])
        with patch("api_tester.suite.send_request", return_value=response or reply()):
            return run_suite(suite)[0]

    def test_all_expectations_met(self):
        result = self.outcome({"status": 200, "format": "json", "max_ms": 100, "has": ["id"],
                               "equals": {"user.city": "Manila"}})
        self.assertTrue(result.passed, result.message)

    def test_failures_are_explained(self):
        cases = [
            ({"status": 404}, "expected status 404, got 200"),
            ({"format": "xml"}, "expected xml body, got json"),
            ({"max_ms": 10}, "took 50 ms"),
            ({"has": ["email"]}, "field 'email' is missing"),
            ({"equals": {"id": 2}}, "expected 2, got 1"),
        ]
        for expect, message in cases:
            with self.subTest(expect=expect):
                result = self.outcome(expect)
                self.assertFalse(result.passed)
                self.assertIn(message, result.message)

    def test_expected_404_passes(self):
        self.assertTrue(self.outcome({"status": 404}, reply(status=404, body="{}")).passed)

    def test_network_error_fails(self):
        response = ApiResponse(method="GET", url="https://x.com", error="Request timed out")
        self.assertIn("timed out", self.outcome({"status": 200}, response).message)

    def test_get_field(self):
        self.assertEqual(get_field([{"a": {"b": 5}}], "0.a.b"), 5)
        with self.assertRaises(KeyError):
            get_field({"a": 1}, "a.b")


class TestSuiteCommand(SuiteFileCase):
    @patch("api_tester.suite.send_request")
    def test_table_and_exit_code(self, mock_send):
        mock_send.return_value = reply()
        output = io.StringIO()
        console = Console(file=output, width=140, color_system=None)
        tests = [{"name": "good", "url": "https://x.com", "expect": {"status": 200}},
                 {"name": "bad", "url": "https://x.com", "expect": {"status": 500}}]
        self.assertEqual(run_suite_file(console, self.write({"tests": tests})), 1)
        self.assertIn("1 passed, 1 failed", output.getvalue())
        self.assertIn("expected status 500, got 200", output.getvalue())
        self.assertEqual(run_suite_file(console, self.write({"tests": tests[:1]})), 0)

    def test_bad_file_returns_2(self):
        with patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(main(["--suite", self.write("{bad")]), 2)


if __name__ == "__main__":
    unittest.main()
