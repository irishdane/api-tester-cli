import io
import unittest

from rich.console import Console

from api_tester.client import ApiResponse
from api_tester.formatter import MAX_TEXT_CHARS, format_size, render_result
from api_tester.parsers import parse_body
from api_tester.validator import validate


def render(show_headers=True, **changes):
    fields = {"method": "GET", "url": "https://example.com", "ok": True, "status_code": 200, "reason": "OK",
              "headers": {"Content-Type": "application/json"}, "body": '{"city": "Manila"}', "elapsed_ms": 10.0}
    fields.update(changes)
    response = ApiResponse(**fields)
    parsed = parse_body(response.body, response.content_type) if response.ok else None
    output = io.StringIO()
    console = Console(file=output, width=120, color_system=None)
    render_result(console, response, parsed, validate(response, parsed), show_headers=show_headers)
    return output.getvalue()


class TestFormatSize(unittest.TestCase):
    def test_small_sizes_stay_in_bytes(self):
        self.assertEqual(format_size(0), "0 bytes")
        self.assertEqual(format_size(1023), "1023 bytes")

    def test_larger_sizes_use_kb(self):
        self.assertEqual(format_size(1024), "1.0 KB")
        self.assertEqual(format_size(1536), "1.5 KB")

    def test_very_large_sizes_use_mb(self):
        self.assertEqual(format_size(1024 * 1024), "1.0 MB")
        self.assertEqual(format_size(2 * 1024 * 1024), "2.0 MB")


class TestRenderResult(unittest.TestCase):
    def test_shows_verdict_status_and_body(self):
        text = render()
        for expected in ("PASS", "200 OK", '"city": "Manila"', "Response headers"):
            self.assertIn(expected, text)

    def test_headers_can_be_hidden(self):
        self.assertNotIn("Response headers", render(show_headers=False))

    def test_network_error_has_no_body(self):
        text = render(ok=False, status_code=None, body="", error="Could not connect")
        self.assertIn("Could not connect", text)
        self.assertNotIn("Body (", text)

    def test_summary_shows_size_in_kb(self):
        self.assertIn("2.0 KB", render(headers={"Content-Type": "text/plain"}, body="a" * 2048))

    def test_empty_body(self):
        self.assertIn("(empty body)", render(status_code=204, body=""))

    def test_long_text_is_cut(self):
        text = render(headers={"Content-Type": "text/plain"}, body="a" * (MAX_TEXT_CHARS + 25))
        self.assertIn("25 more characters not shown", text)

    def test_brackets_from_server_do_not_crash_or_disappear(self):
        text = render(url="https://example.com/[/x]", headers={"Content-Type": "text/plain", "X-Odd": "[/red][bold]"})
        self.assertIn("[/red][bold]", text)
        self.assertIn("https://example.com/[/x]", text)

    def test_secret_in_url_is_hidden_on_screen(self):
        self.assertNotIn("topsecret", render(url="https://example.com/?token=topsecret"))


if __name__ == "__main__":
    unittest.main()
