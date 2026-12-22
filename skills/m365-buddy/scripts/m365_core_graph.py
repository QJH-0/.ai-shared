"""m365_core_graph.py — Resilient HTTP layer for Microsoft Graph.

Shared by every capability. Handles the essentials once so all domains (and any
ad-hoc scripts) inherit them:
  - bearer auth header
  - retry on 429 / 5xx honouring Retry-After
  - transparent @odata.nextLink paging
  - an allow-list so a stray URL cannot turn a Graph call into an SSRF
"""

from __future__ import annotations

import time
from typing import Any

import requests

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
_ALLOWED_PREFIX = "https://graph.microsoft.com/"

_MAX_RETRIES = 5
_TIMEOUT = 120


class GraphError(Exception):
    def __init__(self, status: int, message: str, body: Any = None):
        self.status = status
        self.body = body
        super().__init__(message)


def _full_url(url: str) -> str:
    """Accept either a leading-slash path or a full Graph URL; reject anything else."""
    if url.startswith("/"):
        return GRAPH_BASE + url
    if url.startswith(_ALLOWED_PREFIX):
        return url
    raise GraphError(
        0,
        f"Refusing non-Graph URL (SSRF guard): {url!r}. "
        "Only https://graph.microsoft.com/... or a leading-slash path is allowed.",
    )


def request(
    method: str,
    url: str,
    token: str,
    *,
    params: dict | None = None,
    json: Any = None,
    data: Any = None,
    headers: dict | None = None,
    stream: bool = False,
) -> requests.Response:
    """Single Graph request with retry. Returns the raw Response (use `ok`)."""
    full = _full_url(url)
    h = {"Authorization": f"Bearer {token}"}
    if headers:
        h.update(headers)

    resp: requests.Response | None = None
    for attempt in range(_MAX_RETRIES):
        resp = requests.request(
            method, full, params=params, json=json, data=data,
            headers=h, stream=stream, timeout=_TIMEOUT,
        )
        if resp.status_code == 429 or resp.status_code >= 500:
            if attempt < _MAX_RETRIES - 1:
                ra = resp.headers.get("Retry-After")
                delay = int(ra) if (ra and ra.isdigit()) else min(2 ** attempt, 30)
                time.sleep(delay)
                continue
        return resp
    return resp  # type: ignore[return-value]


def ok(resp: requests.Response) -> requests.Response:
    """Raise GraphError with a helpful message on an error status."""
    if resp.status_code >= 400:
        try:
            body = resp.json()
            msg = body.get("error", {}).get("message", resp.text)
        except (ValueError, AttributeError):
            body = resp.text
            msg = resp.text
        raise GraphError(
            resp.status_code,
            f"Graph {resp.request.method} {resp.url} -> {resp.status_code}: {msg}",
            body,
        )
    return resp


def get_json(url: str, token: str, *, params: dict | None = None) -> dict:
    return ok(request("GET", url, token, params=params)).json()


def paged(url: str, token: str, *, params: dict | None = None, limit: int | None = None) -> list[dict]:
    """Follow @odata.nextLink and return concatenated `value` arrays.

    `limit` caps items so a huge library does not overwhelm the caller; paging
    stops as soon as the cap is reached.
    """
    items: list[dict] = []
    next_url: str | None = url
    first = True
    while next_url:
        body = get_json(next_url, token, params=(params if first else None))
        first = False
        items.extend(body.get("value", []))
        if limit is not None and len(items) >= limit:
            return items[:limit]
        next_url = body.get("@odata.nextLink")
    return items
