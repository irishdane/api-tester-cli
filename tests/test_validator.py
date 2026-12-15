import unittest

from api_tester.client import ApiResponse
from api_tester.parsers import parse_body
from api_tester.validator import FAIL, PASS, SLOW_RESPONSE_MS, WARN, classify_status, validate


def make_response(status=200, body='{"ok": true}', ctype="application/json", ms=100.0,
                  method="GET", url="https://example.com/api"):
    return ApiResponse(method=method, url=url, ok=True, status_code=status, reason="",
                       headers={"Content-Type": ctype}, body=body, elapsed_ms=ms)


class TestClassifyStatus(unittest.TestCase):
    def test_classes(self):
        self.assertEqual(classify_status(200), "success")
        self.assertEqual(classify_status(201), "success")
        self.assertEqual(classify_status(301), "redirect")
        self.assertEqual(classify_status(404), "client error")
        self.assertEqual(classify_status(503), "server error")
        self.assertEqual(classify_status(None), "no response")


class TestValidate(unittest.TestCase):
    def check(self, response):
        return validate(response, parse_body(response.body, response.content_type))

    def test_200_json_passes(self):
        self.assertEqual(self.check(make_response()).verdict, PASS)

    def test_301_warns(self):
        self.assertEqual(self.check(make_response(status=301)).verdict, WARN)

    def test_404_fails(self):
        result = self.check(make_response(status=404))
        self.assertEqual(result.verdict, FAIL)
        self.assertEqual(result.status_class, "client error")

    def test_500_fails(self):
        self.assertEqual(self.check(make_response(status=500)).verdict, FAIL)

    def test_slow_response_warns(self):
        result = self.check(make_response(ms=3500))
        self.assertEqual(result.verdict, WARN)
        self.assertTrue(any("Slow" in m for m in result.messages))

    def test_slow_limit_is_exact(self):
        self.assertEqual(self.check(make_response(ms=SLOW_RESPONSE_MS)).verdict, PASS)
        self.assertEqual(self.check(make_response(ms=SLOW_RESPONSE_MS + 1)).verdict, WARN)

    def test_invalid_json_body_fails(self):
        self.assertEqual(self.check(make_response(body="{broken")).verdict, FAIL)

    def test_empty_get_body_warns(self):
        self.assertEqual(self.check(make_response(body="")).verdict, WARN)

    def test_204_empty_body_passes(self):
        self.assertEqual(self.check(make_response(status=204, body="")).verdict, PASS)

    def test_plain_http_warns(self):
        self.assertEqual(self.check(make_response(url="http://example.com")).verdict, WARN)

    def test_network_error_fails(self):
        response = ApiResponse(method="GET", url="https://example.com", ok=False, error="Request timed out")
        result = validate(response)
        self.assertEqual(result.verdict, FAIL)
        self.assertIn("timed out", result.messages[0])

    def test_verdict_never_improves(self):
        # a 500 that is also slow must stay FAIL, not drop to WARN
        self.assertEqual(self.check(make_response(status=500, ms=5000)).verdict, FAIL)


if __name__ == "__main__":
    unittest.main()
