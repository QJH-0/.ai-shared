"""m365_files_sharing.py — OneDrive discovery + sharing operations.

Covers: create sharing link, search, recent, and shared-with-me. SharePoint site
discovery and arbitrary raw Graph calls are rejected at the CLI boundary
(m365_files_commands) because their permissions are not in the provider
allow-list, so this module carries no code path for them.
"""

from __future__ import annotations

import m365_core_graph as graph
import m365_files_drive as drive


def create_link(token: str, base: str, *, path: str | None, item_id: str | None,
                link_type: str = "view", scope: str = "organization") -> dict:
    """Create a sharing link.

    link_type: view | edit | embed
    scope:     anonymous | organization  (organization = tenant-internal only)
    """
    url = drive.item_ref(base, path=path, item_id=item_id) + "/createLink"
    body = {"type": link_type, "scope": scope}
    data = graph.ok(graph.request("POST", url, token, json=body)).json()
    link = data.get("link", {})
    return {
        "type": link.get("type"),
        "scope": link.get("scope"),
        "webUrl": link.get("webUrl"),
        "shareId": data.get("id"),
    }


def search(token: str, base: str, *, query: str, limit: int | None = 50) -> list[dict]:
    """Search the drive for `query`."""
    q = query.replace("'", "''")
    url = f"{base}/root/search(q='{q}')"
    items = graph.paged(url, token, params={"$top": 200}, limit=limit)
    return [drive.summarize_item(it) for it in items]


def recent(token: str, *, limit: int | None = 25) -> list[dict]:
    items = graph.paged("/me/drive/recent", token, limit=limit)
    return [drive.summarize_item(it) for it in items]


def shared_with_me(token: str, *, limit: int | None = 50) -> list[dict]:
    items = graph.paged("/me/drive/sharedWithMe", token, limit=limit)
    return [drive.summarize_item(it) for it in items]
