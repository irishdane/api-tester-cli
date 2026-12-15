"""Render results in the terminal with colors and tables (rich).

Owner: Parsing and UI Developer.
"""

import json
from typing import List, Optional

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from .client import ApiResponse
from .history import mask_url
from .parsers import EMPTY, JSON, XML, ParsedBody
from .suite import CheckOutcome, Suite
from .validator import FAIL, PASS, WARN, ValidationResult

VERDICT_STYLE = {PASS: "bold white on green", WARN: "bold black on yellow", FAIL: "bold white on red"}
STATUS_COLOR = {
    "success": "green",
    "redirect": "yellow",
    "informational": "cyan",
    "client error": "red",
    "server error": "red",
}
MAX_TEXT_CHARS = 5000


def format_size(num_bytes: int) -> str:
    """Show a size in bytes, KB or MB, whichever is easiest to read."""
    if num_bytes < 1024:
        return f"{num_bytes} bytes"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:,.1f} KB"
    return f"{num_bytes / (1024 * 1024):,.1f} MB"


def status_text(response: ApiResponse, validation: ValidationResult) -> Text:
    if response.status_code is None:
        return Text("no response", style="red")
    color = STATUS_COLOR.get(validation.status_class, "white")
    return Text(f"{response.status_code} {response.reason}".strip(), style=f"bold {color}")


def summary_table(response: ApiResponse, parsed: Optional[ParsedBody], validation: ValidationResult) -> Table:
    table = Table(box=box.ROUNDED, show_header=False, expand=True)
    table.add_column("Field", style="bold cyan", width=14, no_wrap=True)
    table.add_column("Value", overflow="fold", ratio=1)
    table.add_row("Verdict", Text(f" {validation.verdict} ", style=VERDICT_STYLE[validation.verdict]))
    table.add_row("Request", Text(f"{response.method} {mask_url(response.url)}"))
    table.add_row("Status", status_text(response, validation))
    table.add_row("Time", f"{response.elapsed_ms:.1f} ms")
    if response.ok:
        table.add_row("Size", format_size(response.size_bytes))
        table.add_row("Content-Type", Text(response.content_type or "(none)"))
        table.add_row("Body format", parsed.kind.upper() if parsed else "-")
    return table


def headers_table(response: ApiResponse) -> Table:
    table = Table(title="Response headers", box=box.SIMPLE_HEAVY, expand=True)
    table.add_column("Header", style="magenta", no_wrap=True)
    table.add_column("Value", overflow="fold")
    for key in sorted(response.headers, key=str.lower):
        # Text() prints server values as they are; plain strings would be read as rich markup
        table.add_row(Text(key), Text(str(response.headers[key])))
    return table


def checks_panel(validation: ValidationResult) -> Panel:
    lines: List[Text] = []
    for message in validation.messages:
        lines.append(Text(f"- {message}"))
    border = {PASS: "green", WARN: "yellow", FAIL: "red"}[validation.verdict]
    return Panel(Group(*lines), title="Checks", border_style=border)


def body_renderable(parsed: ParsedBody):
    if parsed.kind == EMPTY:
        return Text("(empty body)", style="dim")
    if parsed.kind == JSON and not parsed.error:
        return Syntax(json.dumps(parsed.data, indent=2, ensure_ascii=False), "json", word_wrap=True)
    if parsed.kind == XML and not parsed.error:
        return Syntax(parsed.data, "xml", word_wrap=True)
    text = str(parsed.data)
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS] + f"\n... ({len(text) - MAX_TEXT_CHARS:,} more characters not shown)"
    return Text(text)


def suite_table(suite: Suite, outcomes: List[CheckOutcome]) -> Table:
    table = Table(title=Text(suite.name), box=box.ROUNDED, expand=True)
    table.add_column("Test", style="bold", overflow="fold", ratio=2)
    table.add_column("Request", style="cyan", overflow="fold", ratio=3)
    table.add_column("Got", justify="right")
    table.add_column("ms", justify="right")
    table.add_column("Result")
    table.add_column("Reason", overflow="fold", ratio=3)
    for outcome in outcomes:
        response = outcome.response
        verdict = PASS if outcome.passed else FAIL
        table.add_row(
            Text(outcome.check.name),
            Text(f"{outcome.check.method} {mask_url(outcome.check.url)}"),
            str(response.status_code) if response and response.status_code else "-",
            f"{response.elapsed_ms:.0f}" if response else "-",
            Text(f" {verdict} ", style=VERDICT_STYLE[verdict]),
            Text(outcome.message),
        )
    return table


def render_suite(console: Console, suite: Suite, outcomes: List[CheckOutcome]) -> None:
    console.print(suite_table(suite, outcomes))
    failed = sum(not outcome.passed for outcome in outcomes)
    color = "red" if failed else "green"
    console.print(f"[bold {color}]{len(outcomes) - failed} passed, {failed} failed[/]")


def render_result(
    console: Console,
    response: ApiResponse,
    parsed: Optional[ParsedBody],
    validation: ValidationResult,
    show_headers: bool = True,
) -> None:
    console.print(summary_table(response, parsed, validation))
    console.print(checks_panel(validation))
    if not response.ok:
        return
    if show_headers and response.headers:
        console.print(headers_table(response))
    console.print(Panel(body_renderable(parsed), title=f"Body ({parsed.kind.upper()})", border_style="blue"))
