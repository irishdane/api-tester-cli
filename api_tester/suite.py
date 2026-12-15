"""Run a JSON file of endpoint checks as Python unit tests."""

import json
import os
import re
import unittest
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .client import DEFAULT_TIMEOUT, SUPPORTED_METHODS, ApiResponse, check_url, send_request
from .parsers import JSON, parse_body

EXPECT_KEYS = ("status", "format", "max_ms", "has", "equals")
TEST_KEYS = ("name", "method", "path", "url", "headers", "body", "expect")


class SuiteError(ValueError):
    """The test file is missing or not written correctly."""


@dataclass
class EndpointCheck:
    name: str
    method: str
    url: str
    expect: Dict[str, Any]
    headers: Dict[str, str] = field(default_factory=dict)
    body: Any = None


@dataclass
class Suite:
    name: str
    checks: List[EndpointCheck]


@dataclass
class CheckOutcome:
    check: EndpointCheck
    passed: bool
    message: str = ""
    response: Optional[ApiResponse] = None


def fill_env(value: str) -> str:
    """Replace ${NAME} with an environment variable, so tokens stay out of the file."""
    def lookup(match):
        name = match.group(1)
        if name not in os.environ:
            raise SuiteError(f"Environment variable {name} is not set.")
        return os.environ[name]
    return re.sub(r"\$\{(\w+)\}", lookup, value)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_expect(label: str, expect: Any) -> None:
    if not isinstance(expect, dict) or not expect:
        raise SuiteError(f"{label}: 'expect' must list at least one expected result.")
    unknown = sorted(set(expect) - set(EXPECT_KEYS))
    if unknown:
        raise SuiteError(f"{label}: unknown 'expect' key {', '.join(unknown)}. Use: {', '.join(EXPECT_KEYS)}.")
    if "status" in expect and (not isinstance(expect["status"], int) or isinstance(expect["status"], bool)):
        raise SuiteError(f"{label}: 'status' must be a whole number such as 200.")
    if "max_ms" in expect and not _is_number(expect["max_ms"]):
        raise SuiteError(f"{label}: 'max_ms' must be a number.")
    if "format" in expect and expect["format"] not in ("json", "xml", "text", "empty"):
        raise SuiteError(f"{label}: 'format' must be json, xml, text or empty.")
    has = expect.get("has", [])
    if not isinstance(has, list) or not all(isinstance(item, str) for item in has):
        raise SuiteError(f"{label}: 'has' must be a list of field names.")
    if not isinstance(expect.get("equals", {}), dict):
        raise SuiteError(f"{label}: 'equals' must pair field names with values.")


def _build_check(number: int, item: Any, base_url: str) -> EndpointCheck:
    label = f"Test {number}"
    if not isinstance(item, dict):
        raise SuiteError(f"{label}: must be an object in {{ }}.")
    unknown = sorted(set(item) - set(TEST_KEYS))
    if unknown:
        raise SuiteError(f"{label}: unknown key {', '.join(unknown)}. Use: {', '.join(TEST_KEYS)}.")
    method = str(item.get("method", "GET")).upper()
    if method not in SUPPORTED_METHODS:
        raise SuiteError(f"{label}: unsupported method {method}.")
    url = str(item.get("url") or base_url.rstrip("/") + "/" + str(item.get("path", "")).lstrip("/"))
    problem = check_url(url)
    if problem:
        raise SuiteError(f"{label}: {problem} Set 'url', or 'base_url' and 'path'.")
    headers = item.get("headers", {})
    if not isinstance(headers, dict):
        raise SuiteError(f"{label}: 'headers' must be an object in {{ }}.")
    _check_expect(label, item.get("expect"))
    return EndpointCheck(
        name=str(item.get("name") or f"{method} {url}"),
        method=method,
        url=url,
        expect=item["expect"],
        headers={str(key): fill_env(str(value)) for key, value in headers.items()},
        body=item.get("body"),
    )


def load_suite(path: str) -> Suite:
    try:
        with open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise SuiteError(f"Could not open {path}: {exc.strerror}.") from exc
    except ValueError as exc:
        raise SuiteError(f"{path} is not valid JSON: {exc}") from exc
    tests = data.get("tests") if isinstance(data, dict) else None
    if not isinstance(tests, list) or not tests:
        raise SuiteError(f"{path} needs a 'tests' list with at least one test.")
    base_url = str(data.get("base_url", ""))
    checks = [_build_check(number, item, base_url) for number, item in enumerate(tests, start=1)]
    return Suite(name=str(data.get("name") or os.path.basename(path)), checks=checks)


def get_field(data: Any, path: str) -> Any:
    """Look up a dotted path such as 'address.city' or '0.id'. Raises KeyError if missing."""
    for part in path.split("."):
        if isinstance(data, dict) and part in data:
            data = data[part]
        elif isinstance(data, list) and part.isdecimal() and int(part) < len(data):
            data = data[int(part)]
        else:
            raise KeyError(path)
    return data


class EndpointTestCase(unittest.TestCase):
    """One endpoint check, run as a normal Python unit test."""

    longMessage = False

    def __init__(self, check: EndpointCheck, timeout: float, verify_ssl: bool):
        super().__init__("test_endpoint")
        self.check = check
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.response: Optional[ApiResponse] = None

    def test_endpoint(self):
        check, expect = self.check, self.check.expect
        self.response = response = send_request(
            check.method, check.url, headers=check.headers, json_body=check.body,
            timeout=self.timeout, verify_ssl=self.verify_ssl)
        self.assertTrue(response.ok, response.error)

        if "status" in expect:
            self.assertEqual(response.status_code, expect["status"],
                             f"expected status {expect['status']}, got {response.status_code}")
        if "max_ms" in expect:
            self.assertLessEqual(response.elapsed_ms, expect["max_ms"],
                                 f"took {response.elapsed_ms:.0f} ms, limit is {expect['max_ms']} ms")

        parsed = parse_body(response.body, response.content_type)
        self.assertIsNone(parsed.error, parsed.error)
        if "format" in expect:
            self.assertEqual(parsed.kind, expect["format"],
                             f"expected {expect['format']} body, got {parsed.kind}")

        names = list(expect.get("has", [])) + list(expect.get("equals", {}))
        if names:
            self.assertEqual(parsed.kind, JSON, f"cannot check fields: body is {parsed.kind}, not json")
        for name in names:
            try:
                get_field(parsed.data, name)
            except KeyError:
                self.fail(f"field '{name}' is missing")
        for name, wanted in expect.get("equals", {}).items():
            actual = get_field(parsed.data, name)
            self.assertEqual(actual, wanted, f"field '{name}': expected {wanted!r}, got {actual!r}")


class OutcomeCollector(unittest.TestResult):
    """Collect unittest results so the formatter can show them in a table."""

    def __init__(self):
        super().__init__()
        self.outcomes: List[CheckOutcome] = []

    def _add(self, test, passed, message=""):
        self.outcomes.append(CheckOutcome(test.check, passed, message, test.response))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._add(test, True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._add(test, False, str(err[1]))

    def addError(self, test, err):
        super().addError(test, err)
        self._add(test, False, f"unexpected error: {err[1]}")


def run_suite(suite: Suite, timeout: float = DEFAULT_TIMEOUT, verify_ssl: bool = True) -> List[CheckOutcome]:
    tests = unittest.TestSuite(EndpointTestCase(check, timeout, verify_ssl) for check in suite.checks)
    collector = OutcomeCollector()
    tests.run(collector)
    return collector.outcomes
