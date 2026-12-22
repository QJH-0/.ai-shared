"""m365_files_crud.py — Create / read / update / delete operations on drive items.

Covers: list, stat, mkdir, delete, move, rename, copy. Upload/download live in
transfer.py; links/search live in sharing.py. Each function takes an already
resolved drive `base` (see drive.resolve_base) plus a path or item id.
"""

from __future__ import annotations

import m365_core_graph as graph
import m365_files_drive as drive


def list_children(token: str, base: str, *, path: str | None, item_id: str | None,
                  limit: int | None = None) -> list[dict]:
    url = drive.children_ref(base, path=path, item_id=item_id)
    items = graph.paged(url, token, params={"$top": 200}, limit=limit)
    return [drive.summarize_item(it) for it in items]


def stat(token: str, base: str, *, path: str | None, item_id: str | None) -> dict:
    url = drive.item_ref(base, path=path, item_id=item_id)
    it = graph.get_json(url, token)
    summary = drive.summarize_item(it)
    summary["parentReference"] = it.get("parentReference")
    summary["createdDateTime"] = it.get("createdDateTime")
    return summary


def mkdir(token: str, base: str, *, parent_path: str | None, parent_id: str | None,
          name: str, conflict: str = "fail") -> dict:
    """Create a folder `name` under the given parent (path or id)."""
    url = drive.children_ref(base, path=parent_path, item_id=parent_id)
    body = {
        "name": name,
        "folder": {},
        "@microsoft.graph.conflictBehavior": conflict,  # fail | replace | rename
    }
    it = graph.ok(graph.request("POST", url, token, json=body)).json()
    return drive.summarize_item(it)


def delete(token: str, base: str, *, path: str | None, item_id: str | None) -> dict:
    url = drive.item_ref(base, path=path, item_id=item_id)
    resp = graph.ok(graph.request("DELETE", url, token))
    return {"deleted": True, "status": resp.status_code}


def rename(token: str, base: str, *, path: str | None, item_id: str | None,
           new_name: str) -> dict:
    url = drive.item_ref(base, path=path, item_id=item_id)
    it = graph.ok(graph.request("PATCH", url, token, json={"name": new_name})).json()
    return drive.summarize_item(it)


def move(token: str, base: str, *, path: str | None, item_id: str | None,
         new_parent_id: str, new_name: str | None = None) -> dict:
    """Move an item under a new parent folder (by parent item id)."""
    url = drive.item_ref(base, path=path, item_id=item_id)
    body: dict = {"parentReference": {"id": new_parent_id}}
    if new_name:
        body["name"] = new_name
    it = graph.ok(graph.request("PATCH", url, token, json=body)).json()
    return drive.summarize_item(it)


def copy(token: str, base: str, *, path: str | None, item_id: str | None,
         new_parent_id: str | None = None, new_name: str | None = None) -> dict:
    """Copy an item. Graph performs this asynchronously and returns 202 with a
    Location header pointing at a monitor URL to poll for completion."""
    url = drive.item_ref(base, path=path, item_id=item_id) + "/copy"
    body: dict = {}
    if new_parent_id:
        body["parentReference"] = {"id": new_parent_id}
    if new_name:
        body["name"] = new_name
    resp = graph.ok(graph.request("POST", url, token, json=body or None))
    return {
        "accepted": True,
        "status": resp.status_code,
        "monitorUrl": resp.headers.get("Location"),
        "note": "Copy is async; poll monitorUrl for progress/completion.",
    }
