"""Send HTTP requests to REST API endpoints over HTTPS.

Owner: Lead Python Developer.
"""

import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

import requests

SUPPORTED_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
DEFAULT_TIMEOUT = 10  # seconds


@dataclass
class ApiResponse:
    """Everything the rest of the app needs to know about one request."""

    method: str
    url: str
    ok: bool = False  # True when a response came back (any status code)
    status_code: Optional[int] = None
    reason: str = ""
    headers: Dict[str, str] = field(default_factory=dict)
    body: str = ""
    elapsed_ms: float = 0.0
    error: Optional[str] = None

    @property
    def content_type(self) -> str:
        for key, value in self.headers.items():
            if key.lower() == "content-type":
                return value
        return ""

    @property
    def size_bytes(self) -> int:
        return len(self.body.encode("utf-8"))


def check_url(url: str) -> Optional[str]:
    """Return an error message if the URL cannot be used, otherwise None."""
    if not url or not url.strip():
        return "URL is empty."
    if not url.lower().startswith(("http://", "https://")):
        return "URL must start with https:// (or http://)."
    return None


def send_request(
    method: str,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    json_body: Any = None,
    timeout: float = DEFAULT_TIMEOUT,
    verify_ssl: bool = True,
) -> ApiResponse:
    """Send one request and return an ApiResponse. Never raises for network errors."""
    method = method.upper().strip()
    url = url.strip()
    result = ApiResponse(method=method, url=url)

    if method not in SUPPORTED_METHODS:
        result.error = f"Unsupported method {method}. Use one of: {', '.join(SUPPORTED_METHODS)}."
        return result

    url_problem = check_url(url)
    if url_problem:
        result.error = url_problem
        return result

    start = time.perf_counter()
    try:
        with requests.Session() as session:
            response = session.request(
                method,
                url,
                headers=headers or {},
                json=json_body,
                timeout=timeout,
                verify=verify_ssl,
            )
    except requests.exceptions.Timeout:
        result.error = f"Request timed out after {timeout} seconds."
    except requests.exceptions.SSLError:
        result.error = "SSL certificate verification failed. The server's HTTPS certificate is not trusted."
    except requests.exceptions.ConnectionError:
        result.error = "Could not connect to the server. Check the URL and your internet connection."
    except (requests.exceptions.InvalidURL, requests.exceptions.MissingSchema):
        result.error = "The URL is not valid."
    except requests.exceptions.RequestException as exc:
        result.error = f"Request failed: {exc}"
    else:
        result.ok = True
        result.status_code = response.status_code
        result.reason = response.reason or ""
        result.headers = dict(response.headers)
        result.body = response.text
    finally:
        result.elapsed_ms = round((time.perf_counter() - start) * 1000, 1)

    return result
