import unittest
from unittest.mock import Mock, patch

import requests

from api_tester.client import check_url, send_request

SESSION_REQUEST = "api_tester.client.requests.Session.request"


def fake_response(status=200, text='{"id": 1}', headers=None, reason="OK"):
    response = Mock()
    response.status_code = status
    response.reason = reason
    response.text = text
    response.headers = headers or {"Content-Type": "application/json"}
    return response


class TestCheckUrl(unittest.TestCase):
    def test_valid(self):
        self.assertIsNone(check_url("https://api.github.com"))

    def test_missing_scheme(self):
        self.assertIn("https://", check_url("api.github.com"))

    def test_empty(self):
        self.assertIsNotNone(check_url("   "))


class TestSendRequest(unittest.TestCase):
    @patch(SESSION_REQUEST)
    def test_success_fills_response(self, mock_request):
        mock_request.return_value = fake_response()
        result = send_request("get", "https://example.com/posts/1")
        self.assertTrue(result.ok)
        self.assertEqual(result.method, "GET")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.body, '{"id": 1}')
        self.assertEqual(result.content_type, "application/json")
        self.assertGreaterEqual(result.elapsed_ms, 0)

    @patch(SESSION_REQUEST)
    def test_sends_method_headers_body_and_verifies_ssl(self, mock_request):
        mock_request.return_value = fake_response(status=201)
        send_request("POST", "https://example.com/posts", headers={"X-Test": "1"},
                     json_body={"title": "hi"}, timeout=5)
        args, kwargs = mock_request.call_args
        self.assertEqual(args, ("POST", "https://example.com/posts"))
        self.assertEqual(kwargs["headers"], {"X-Test": "1"})
        self.assertEqual(kwargs["json"], {"title": "hi"})
        self.assertEqual(kwargs["timeout"], 5)
        self.assertTrue(kwargs["verify"])

    @patch(SESSION_REQUEST)
    def test_http_error_status_is_still_a_response(self, mock_request):
        mock_request.return_value = fake_response(status=404, reason="Not Found")
        result = send_request("GET", "https://example.com/missing")
        self.assertTrue(result.ok)
        self.assertEqual(result.status_code, 404)

    @patch(SESSION_REQUEST)
    def test_timeout_returns_error(self, mock_request):
        mock_request.side_effect = requests.exceptions.Timeout
        result = send_request("GET", "https://httpbin.org/delay/10")
        self.assertFalse(result.ok)
        self.assertIn("timed out", result.error)

    @patch(SESSION_REQUEST)
    def test_ssl_error_returns_error(self, mock_request):
        mock_request.side_effect = requests.exceptions.SSLError
        result = send_request("GET", "https://expired.badssl.com")
        self.assertFalse(result.ok)
        self.assertIn("SSL", result.error)

    @patch(SESSION_REQUEST)
    def test_connection_error_returns_error(self, mock_request):
        mock_request.side_effect = requests.exceptions.ConnectionError
        result = send_request("GET", "https://does-not-exist.invalid")
        self.assertFalse(result.ok)
        self.assertIn("Could not connect", result.error)

    @patch(SESSION_REQUEST)
    def test_bad_method_is_rejected_without_sending(self, mock_request):
        result = send_request("FETCH", "https://example.com")
        self.assertFalse(result.ok)
        self.assertIn("Unsupported method", result.error)
        mock_request.assert_not_called()

    @patch(SESSION_REQUEST)
    def test_bad_url_is_rejected_without_sending(self, mock_request):
        result = send_request("GET", "example.com")
        self.assertFalse(result.ok)
        mock_request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
