"""Save request history and export responses, with secrets masked.

Owner: Parsing and UI Developer.
"""

import json
import os
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import unquote, urlsplit, urlunsplit

from .client import ApiResponse

DEFAULT_HISTORY_FILE = os.path.join(os.path.expanduser("~"), ".api_tester_history.json")
MAX_HISTORY = 50
SECRET_HEADERS = ("authorization", "x-api-key", "api-key", "x-auth-token", "proxy-authorization")
SECRET_PARAMS = ("key", "api_key", "apikey", "api-key", "access_key", "token", "access_token", "auth",
                 "password", "secret", "client_secret", "signature", "sig", "appid")


def mask_secret(value: str) -> str:
    """Keep the auth scheme and the first 4 characters, hide the rest."""
    if not value:
        return value
    scheme, _, token = value.partition(" ")
    if token and scheme.lower() in ("bearer", "basic", "token"):
        return f"{scheme} {mask_secret(token)}"
    if len(value) <= 4:
        return "****"
    return value[:4] + "****"


def mask_headers(headers: Optional[Dict[str, str]]) -> Dict[str, str]:
    masked = {}
    for key, value in (headers or {}).items():
        masked[key] = mask_secret(value) if key.lower() in SECRET_HEADERS else value
    return masked


def mask_url(url: str) -> str:
    """Hide passwords and secret query parameters, such as ?api_key=..., in a URL."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    netloc = parts.netloc
    if "@" in netloc:
        netloc = "****@" + netloc.rpartition("@")[2]
    params = []
    for param in parts.query.split("&"):
        name, sep, value = param.partition("=")
        if value and unquote(name).lower() in SECRET_PARAMS:
            param = f"{name}{sep}****"
        params.append(param)
    return urlunsplit((parts.scheme, netloc, parts.path, "&".join(params), parts.fragment))


def mask_error(response: ApiResponse) -> Optional[str]:
    """Error messages can repeat the URL, so mask it there too."""
    if not response.error:
        return response.error
    return response.error.replace(response.url, mask_url(response.url))


def load_history(path: str = DEFAULT_HISTORY_FILE) -> List[dict]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def save_entry(
    response: ApiResponse,
    request_headers: Optional[Dict[str, str]] = None,
    verdict: str = "",
    path: str = DEFAULT_HISTORY_FILE,
) -> dict:
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "method": response.method,
        "url": mask_url(response.url),
        "request_headers": mask_headers(request_headers),
        "status": response.status_code,
        "elapsed_ms": response.elapsed_ms,
        "verdict": verdict,
        "error": mask_error(response),
    }
    history = load_history(path)
    history.append(entry)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(history[-MAX_HISTORY:], fh, indent=2)
    return entry


def export_response(response: ApiResponse, path: str) -> str:
    """Write the full response to a JSON file and return the path."""
    data = {
        "method": response.method,
        "url": mask_url(response.url),
        "status": response.status_code,
        "reason": response.reason,
        "elapsed_ms": response.elapsed_ms,
        "headers": response.headers,
        "body": response.body,
        "error": mask_error(response),
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    return path
