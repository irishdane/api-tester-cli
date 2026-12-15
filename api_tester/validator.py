"""Check a response and decide PASS / WARN / FAIL.

Owner: QA and Testing Engineer.
"""

from dataclasses import dataclass, field
from typing import List, Optional

from .client import ApiResponse
from .parsers import EMPTY, ParsedBody

PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"

SLOW_RESPONSE_MS = 2000

_RANK = {PASS: 0, WARN: 1, FAIL: 2}


@dataclass
class ValidationResult:
    verdict: str = PASS
    status_class: str = ""
    messages: List[str] = field(default_factory=list)

    def add(self, verdict: str, message: str) -> None:
        """Record a finding; the overall verdict only ever gets worse."""
        self.messages.append(message)
        if _RANK[verdict] > _RANK[self.verdict]:
            self.verdict = verdict


def classify_status(code: Optional[int]) -> str:
    if code is None:
        return "no response"
    if 100 <= code < 200:
        return "informational"
    if 200 <= code < 300:
        return "success"
    if 300 <= code < 400:
        return "redirect"
    if 400 <= code < 500:
        return "client error"
    if 500 <= code < 600:
        return "server error"
    return "unknown"


def validate(
    response: ApiResponse,
    parsed: Optional[ParsedBody] = None,
    slow_ms: float = SLOW_RESPONSE_MS,
) -> ValidationResult:
    result = ValidationResult(status_class=classify_status(response.status_code))

    if not response.ok:
        result.add(FAIL, response.error or "No response received.")
        return result

    code = response.status_code
    status_text = f"{code} {response.reason}".strip()
    if result.status_class == "success":
        result.add(PASS, f"Status {status_text} (success).")
    elif result.status_class in ("redirect", "informational"):
        result.add(WARN, f"Status {status_text} ({result.status_class}).")
    elif result.status_class == "client error":
        result.add(FAIL, f"Status {status_text}: the request was rejected (check URL, body or token).")
    elif result.status_class == "server error":
        result.add(FAIL, f"Status {status_text}: the server failed to handle the request.")
    else:
        result.add(WARN, f"Unusual status code {code}.")

    if response.elapsed_ms > slow_ms:
        result.add(WARN, f"Slow response: {response.elapsed_ms:.0f} ms (limit {slow_ms:.0f} ms).")

    if parsed is not None:
        if parsed.error:
            result.add(FAIL, parsed.error)
        if parsed.warning:
            result.add(WARN, parsed.warning)
        if parsed.kind == EMPTY and code not in (204, 304) and response.method == "GET":
            result.add(WARN, "Response body is empty.")

    if response.url.lower().startswith("http://"):
        result.add(WARN, "Request used plain HTTP; data was not encrypted.")

    return result
