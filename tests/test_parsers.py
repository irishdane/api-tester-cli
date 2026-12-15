import unittest

from api_tester.parsers import EMPTY, JSON, TEXT, XML, parse_body


class TestParseBody(unittest.TestCase):
    def test_valid_json(self):
        parsed = parse_body('{"id": 1, "title": "hello"}', "application/json; charset=utf-8")
        self.assertEqual(parsed.kind, JSON)
        self.assertEqual(parsed.data["title"], "hello")
        self.assertIsNone(parsed.error)

    def test_json_list(self):
        parsed = parse_body("[1, 2, 3]", "application/json")
        self.assertEqual(parsed.data, [1, 2, 3])

    def test_malformed_json_reports_error(self):
        parsed = parse_body('{"id": 1,', "application/json")
        self.assertEqual(parsed.kind, JSON)
        self.assertIsNotNone(parsed.error)
        self.assertIn("not valid JSON", parsed.error)

    def test_valid_xml_is_pretty_printed(self):
        parsed = parse_body("<root><item>1</item></root>", "application/xml")
        self.assertEqual(parsed.kind, XML)
        self.assertIsNone(parsed.error)
        self.assertIn("  <item>1</item>", parsed.data)

    def test_malformed_xml_reports_error(self):
        parsed = parse_body("<root><item></root>", "text/xml")
        self.assertEqual(parsed.kind, XML)
        self.assertIn("not valid XML", parsed.error)

    def test_xml_entity_attack_is_blocked(self):
        bomb = (
            '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
            '<!ENTITY lol2 "&lol;&lol;&lol;">]><lolz>&lol2;</lolz>'
        )
        parsed = parse_body(bomb, "application/xml")
        self.assertIsNotNone(parsed.error)

    def test_plain_text(self):
        parsed = parse_body("Hello, world", "text/plain")
        self.assertEqual(parsed.kind, TEXT)
        self.assertEqual(parsed.data, "Hello, world")

    def test_empty_body(self):
        self.assertEqual(parse_body("", "application/json").kind, EMPTY)
        self.assertEqual(parse_body("   \n", "").kind, EMPTY)

    def test_mislabelled_json_is_detected_with_warning(self):
        parsed = parse_body('{"ok": true}', "text/plain")
        self.assertEqual(parsed.kind, JSON)
        self.assertTrue(parsed.data["ok"])
        self.assertIn("labelled as text/plain", parsed.warning)

    def test_missing_content_type_xml(self):
        parsed = parse_body('<?xml version="1.0"?><a>1</a>', "")
        self.assertEqual(parsed.kind, XML)
        self.assertIsNotNone(parsed.warning)

    def test_html_stays_text(self):
        parsed = parse_body("<!DOCTYPE html><html><body>Hi</body></html>", "text/html")
        self.assertEqual(parsed.kind, TEXT)
        self.assertIsNone(parsed.warning)


if __name__ == "__main__":
    unittest.main()
