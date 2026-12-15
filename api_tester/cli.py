"""Interactive menu and command-line entry point.

Owner: Lead Python Developer.

Three ways to run it:
    python -m api_tester                       # interactive menu
    python -m api_tester GET https://...       # one request, then exit
    python -m api_tester --suite tests.json    # run a file of endpoint tests
"""

import argparse
import json
import os
import sys
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from . import __version__
from .client import DEFAULT_TIMEOUT, SUPPORTED_METHODS, ApiResponse, check_url, send_request
from .formatter import render_result, render_suite
from .history import DEFAULT_HISTORY_FILE, export_response, load_history, mask_url, save_entry
from .parsers import parse_body
from .suite import SuiteError, load_suite, run_suite
from .validator import FAIL, ValidationResult, validate

BODY_METHODS = ("POST", "PUT", "PATCH")
TOKEN_ENV_VAR = "API_TESTER_TOKEN"
TOKEN_HOST_ENV_VAR = "API_TESTER_TOKEN_HOST"

SAMPLE_ENDPOINTS = [
    ("GET", "https://jsonplaceholder.typicode.com/posts/1", "JSON, success"),
    ("POST", "https://jsonplaceholder.typicode.com/posts", 'JSON body, e.g. {"title": "hi"}'),
    ("GET", "https://httpbin.org/xml", "XML response"),
    ("GET", "https://httpbin.org/status/404", "Client error"),
    ("GET", "https://httpbin.org/status/500", "Server error"),
    ("GET", "https://httpbin.org/delay/3", "Slow response"),
    ("GET", "https://ipapi.co/8.8.8.8/json/", "IP geolocation"),
    ("GET", "https://api.open-meteo.com/v1/forecast?latitude=14.6&longitude=121.0&current_weather=true",
     "Weather (Manila)"),
    ("GET", "https://api.github.com/repos/python/cpython", "GitHub REST API"),
    ("GET", "https://pokeapi.co/api/v2/pokemon/pikachu", "Large JSON response"),
    ("GET", "https://expired.badssl.com/", "SSL error"),
]


# ---------- helpers (pure functions, easy to unit test) ----------

def parse_header(line: str) -> Tuple[str, str]:
    """Turn 'Key: Value' into ('Key', 'Value'). Raises ValueError if malformed."""
    key, sep, value = line.partition(":")
    if not sep or not key.strip():
        raise ValueError(f"Header must look like 'Key: Value', got: {line!r}")
    return key.strip(), value.strip()


def parse_json_body(text: Optional[str]):
    """Return a Python object from JSON text, or None for blank input. Raises ValueError if invalid."""
    if text is None or not text.strip():
        return None
    return json.loads(text)


def build_headers(header_lines: List[str], token: Optional[str]) -> Dict[str, str]:
    headers: Dict[str, str] = {"Accept": "application/json, application/xml;q=0.9, */*;q=0.8"}
    for line in header_lines:
        key, value = parse_header(line)
        headers[key] = value
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def env_token(url: str) -> Optional[str]:
    """Return the saved token only for HTTPS requests to the host it belongs to."""
    token = os.environ.get(TOKEN_ENV_VAR)
    allowed_host = os.environ.get(TOKEN_HOST_ENV_VAR, "").strip().lower()
    if not token or not allowed_host:
        return None
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    return token if parts.scheme.lower() == "https" and host == allowed_host else None


def run_request(
    console: Console,
    method: str,
    url: str,
    headers: Dict[str, str],
    body=None,
    timeout: float = DEFAULT_TIMEOUT,
    verify_ssl: bool = True,
    history_path: str = DEFAULT_HISTORY_FILE,
    show_headers: bool = True,
) -> Tuple[ApiResponse, ValidationResult]:
    """Send -> parse -> validate -> display -> save. Returns the response and its verdict."""
    with console.status(f"Sending {method} {escape(mask_url(url))} ..."):
        response = send_request(method, url, headers=headers, json_body=body, timeout=timeout, verify_ssl=verify_ssl)
    parsed = parse_body(response.body, response.content_type) if response.ok else None
    validation = validate(response, parsed)
    render_result(console, response, parsed, validation, show_headers=show_headers)
    try:
        save_entry(response, headers, validation.verdict, path=history_path)
    except OSError as exc:
        console.print(f"[yellow]Could not save history: {escape(str(exc))}[/yellow]")
    return response, validation


def run_suite_file(console: Console, path: str, timeout: float = DEFAULT_TIMEOUT, verify_ssl: bool = True) -> int:
    """Run a file of endpoint tests. Returns 0 if all pass, 1 if any fail, 2 if the file is not usable."""
    try:
        suite = load_suite(path)
    except SuiteError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        return 2
    with console.status(f"Running {len(suite.checks)} tests ..."):
        outcomes = run_suite(suite, timeout=timeout, verify_ssl=verify_ssl)
    render_suite(console, suite, outcomes)
    return 0 if all(outcome.passed for outcome in outcomes) else 1


# ---------- interactive mode ----------

def ask_method(console: Console) -> str:
    while True:
        method = Prompt.ask(f"Method [dim]({'/'.join(SUPPORTED_METHODS)})[/dim]", default="GET").upper().strip()
        if method in SUPPORTED_METHODS:
            return method
        console.print(f"[red]Choose one of: {', '.join(SUPPORTED_METHODS)}[/red]")


def ask_url(console: Console) -> str:
    while True:
        url = Prompt.ask("URL").strip()
        problem = check_url(url)
        if not problem:
            return url
        console.print(f"[red]{problem}[/red]")


def ask_headers(console: Console) -> List[str]:
    lines = []
    console.print("[dim]Add headers as 'Key: Value'. Press Enter on an empty line to finish.[/dim]")
    while True:
        line = Prompt.ask("Header", default="", show_default=False).strip()
        if not line:
            return lines
        try:
            parse_header(line)
            lines.append(line)
        except ValueError as exc:
            console.print(f"[red]{escape(str(exc))}[/red]")


def ask_body(console: Console):
    console.print("[dim]Enter a JSON body on one line, or press Enter for no body.[/dim]")
    while True:
        text = Prompt.ask("JSON body", default="", show_default=False)
        try:
            return parse_json_body(text)
        except ValueError as exc:
            console.print(f"[red]Invalid JSON: {escape(str(exc))}[/red]")


def show_samples(console: Console) -> None:
    table = Table(title="Sample endpoints to try", box=box.ROUNDED)
    table.add_column("#", justify="right")
    table.add_column("Method", style="bold")
    table.add_column("URL", style="cyan", overflow="fold")
    table.add_column("Shows")
    for i, (method, url, note) in enumerate(SAMPLE_ENDPOINTS, start=1):
        table.add_row(str(i), method, url, note)
    console.print(table)


def show_history(console: Console, path: str) -> None:
    entries = load_history(path)[-10:]
    if not entries:
        console.print("[dim]No history yet.[/dim]")
        return
    table = Table(title="Last 10 requests", box=box.ROUNDED)
    for col in ("Time", "Method", "URL", "Status", "ms", "Verdict"):
        table.add_column(col, overflow="fold")
    colors = {"PASS": "green", "WARN": "yellow", "FAIL": "red"}
    for e in reversed(entries):
        verdict = e.get("verdict", "")
        table.add_row(
            e.get("time", ""),
            e.get("method", ""),
            escape(e.get("url", "")),
            str(e.get("status") or "-"),
            str(e.get("elapsed_ms", "")),
            f"[{colors.get(verdict, 'white')}]{verdict}[/]",
        )
    console.print(table)


def interactive(console: Console, args: argparse.Namespace) -> int:
    console.print(Panel.fit(
        f"[bold cyan]Interactive REST API Tester[/bold cyan] v{__version__}\n"
        "Send requests, inspect JSON/XML responses, and catch errors.",
        border_style="cyan",
    ))
    last_response: Optional[ApiResponse] = None

    while True:
        console.print(
            "\n[bold]1[/] Send a request   [bold]2[/] Sample endpoints   [bold]3[/] History   "
            "[bold]4[/] Export last response   [bold]5[/] Run a test file   [bold]0[/] Exit"
        )
        choice = Prompt.ask("Choose", choices=["1", "2", "3", "4", "5", "0"], default="1")

        if choice == "0":
            console.print("Goodbye!")
            return 0
        if choice == "2":
            show_samples(console)
        elif choice == "3":
            show_history(console, args.history_file)
        elif choice == "4":
            if last_response is None:
                console.print("[yellow]Send a request first.[/yellow]")
                continue
            path = Prompt.ask("Save to", default="response.json")
            try:
                export_response(last_response, path)
                console.print(f"[green]Saved to {escape(os.path.abspath(path))}[/green]")
            except OSError as exc:
                console.print(f"[red]Could not save: {escape(str(exc))}[/red]")
        elif choice == "5":
            path = Prompt.ask("Test file", default=os.path.join("examples", "demo_suite.json"))
            run_suite_file(console, path, timeout=args.timeout, verify_ssl=not args.insecure)
        elif choice == "1":
            method = ask_method(console)
            url = ask_url(console)
            header_lines = ask_headers(console)
            req_token = Prompt.ask(
                "Bearer token [dim](Enter to skip)[/dim]", password=True, default="", show_default=False
            ) or args.token or env_token(url)
            body = ask_body(console) if method in BODY_METHODS else None
            headers = build_headers(header_lines, req_token)
            last_response, _ = run_request(
                console, method, url, headers, body,
                timeout=args.timeout, verify_ssl=not args.insecure, history_path=args.history_file,
            )


# ---------- argument parsing / entry point ----------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="api-tester",
        description="Test REST API endpoints from the command line. Run with no arguments for the interactive menu.",
    )
    parser.add_argument("method", nargs="?", help="HTTP method (GET, POST, PUT, PATCH, DELETE) or the URL for a GET")
    parser.add_argument("url", nargs="?", help="Endpoint URL, e.g. https://jsonplaceholder.typicode.com/posts/1")
    parser.add_argument("-H", "--header", action="append", default=[], help="Header as 'Key: Value' (repeatable)")
    parser.add_argument("-d", "--data", help="JSON request body")
    parser.add_argument("--token", help=f"Bearer token (or set {TOKEN_ENV_VAR} and {TOKEN_HOST_ENV_VAR})")
    parser.add_argument("--suite", metavar="FILE", help="Run the endpoint tests in a JSON file")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Timeout in seconds (default 10)")
    parser.add_argument("--insecure", action="store_true", help="Skip SSL certificate verification (lab use only)")
    parser.add_argument("--no-headers", action="store_true", help="Hide the response headers table")
    parser.add_argument("--history-file", default=DEFAULT_HISTORY_FILE, help="Where to save request history")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def resolve_method_url(method: Optional[str], url: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """Allow `api-tester https://...` as a shortcut for a GET."""
    if method and not url and method.lower().startswith(("http://", "https://")):
        return "GET", method
    return (method.upper() if method else None), url


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    console = Console()
    method, url = resolve_method_url(args.method, args.url)

    try:
        if args.suite:
            if method:
                parser.error("use either --suite or a single request, not both")
            return run_suite_file(console, args.suite, timeout=args.timeout, verify_ssl=not args.insecure)
        if not method:
            return interactive(console, args)
        if not url:
            parser.error("a URL is required, e.g. api-tester GET https://httpbin.org/get")
        try:
            headers = build_headers(args.header, args.token or env_token(url))
            body = parse_json_body(args.data)
        except ValueError as exc:
            parser.error(str(exc))
        _, validation = run_request(
            console, method, url, headers, body,
            timeout=args.timeout, verify_ssl=not args.insecure,
            history_path=args.history_file, show_headers=not args.no_headers,
        )
        return 1 if validation.verdict == FAIL else 0
    except (KeyboardInterrupt, EOFError):
        console.print("\nCancelled.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
