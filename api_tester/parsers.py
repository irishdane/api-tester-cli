"""Parse API response bodies (JSON, XML, plain text).

Owner: Parsing and UI Developer.
"""

import json
from dataclasses import dataclass
from typing import Any, Optional

from defusedxml import ElementTree
from defusedxml.minidom import parseString

JSON = "json"
XML = "xml"
TEXT = "text"
EMPTY = "empty"


@dataclass
class ParsedBody:
    kind: str  # one of JSON, XML, TEXT, EMPTY
    data: Any = None  # dict/list for JSON, pretty string for XML, raw string for text
    error: Optional[str] = None  # body claims a format but is not valid
    warning: Optional[str] = None  # body parsed, but something looks off


def parse_json(body: str) -> Any:
    return json.loads(body)


def parse_xml(body: str) -> str:
    """Validate XML safely and return it pretty-printed."""
    ElementTree.fromstring(body)  # raises ParseError if invalid
    pretty = parseString(body).toprettyxml(indent="  ")
    # minidom adds blank lines; drop them
    return "\n".join(line for line in pretty.splitlines() if line.strip())


def _looks_like_json(body: str) -> bool:
    return body.lstrip()[:1] in ("{", "[")


def _looks_like_xml(body: str) -> bool:
    start = body.lstrip()[:100].lower()
    return start.startswith("<?xml") or (start.startswith("<") and "<html" not in start and "<!doctype" not in start)


def parse_body(body: str, content_type: str = "") -> ParsedBody:
    """Pick a parser from the Content-Type header, falling back to sniffing the body."""
    if body is None or not body.strip():
        return ParsedBody(kind=EMPTY, data="")

    ctype = (content_type or "").lower()

    if "json" in ctype:
        try:
            return ParsedBody(kind=JSON, data=parse_json(body))
        except ValueError as exc:
            return ParsedBody(kind=JSON, data=body, error=f"Body is labelled JSON but is not valid JSON ({exc}).")

    if "xml" in ctype:
        try:
            return ParsedBody(kind=XML, data=parse_xml(body))
        except Exception as exc:  # ParseError and defusedxml security errors
            return ParsedBody(kind=XML, data=body, error=f"Body is labelled XML but is not valid XML ({exc}).")

    # Content-Type is missing or says text/html/plain: check whether the body is really JSON or XML.
    label = content_type or "no Content-Type"
    if _looks_like_json(body):
        try:
            return ParsedBody(kind=JSON, data=parse_json(body), warning=f"Server sent JSON labelled as {label}.")
        except ValueError:
            pass
    if "html" not in ctype and _looks_like_xml(body):
        try:
            return ParsedBody(kind=XML, data=parse_xml(body), warning=f"Server sent XML labelled as {label}.")
        except Exception:
            pass

    return ParsedBody(kind=TEXT, data=body)
