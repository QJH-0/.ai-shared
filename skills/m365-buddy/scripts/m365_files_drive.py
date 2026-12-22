"""m365_files_drive.py — Target drive resolution and item addressing.

Microsoft Graph addresses files under a *drive*. This module turns the CLI's
target flags into the right Graph base path, and builds item references either
by path or by id.

Target selection (mutually exclusive, default = the user's OneDrive):
  (default)                 -> /me/drive
  --site <host>:/sites/x    -> disabled (no Sites.* scope)
  --drive-id <id>           -> /drives/{id}   (explicit drive id)

Item addressing within a drive base:
  by path:  {base}/root:/Folder/Sub/file.txt:      (root when path is empty)
  by id:    {base}/items/{item-id}
"""

from __future__ import annotations

import m365_core_config as config


def resolve_base(token: str, *, site: str | None = None, drive_id: str | None = None) -> str:
    """Return the Graph drive base path for the requested target."""
    if drive_id:
        return f"/drives/{drive_id}"
    if site:
        raise config.UnsupportedCapability(
            "SharePoint site targeting is disabled: this application does not "
            "request a Sites.* permission. Use the signed-in user's OneDrive "
            "or an explicit drive id instead."
        )
    return "/me/drive"


def item_ref(base: str, *, path: str | None = None, item_id: str | None = None) -> str:
    """Build the Graph URL for a specific item within a drive base."""
    if item_id:
        return f"{base}/items/{item_id}"
    if path is None or path.strip("/") == "":
        return f"{base}/root"
    clean = path.strip("/")
    return f"{base}/root:/{clean}:"


def children_ref(base: str, *, path: str | None = None, item_id: str | None = None) -> str:
    """Build the Graph URL for listing children of a folder."""
    if item_id:
        return f"{base}/items/{item_id}/children"
    if path is None or path.strip("/") == "":
        return f"{base}/root/children"
    clean = path.strip("/")
    return f"{base}/root:/{clean}:/children"


def summarize_item(it: dict) -> dict:
    """Compact, uniform view of a driveItem for machine + human consumption."""
    return {
        "id": it.get("id"),
        "name": it.get("name"),
        "type": "folder" if "folder" in it else ("file" if "file" in it else "other"),
        "size": it.get("size"),
        "childCount": (it.get("folder") or {}).get("childCount") if "folder" in it else None,
        "lastModifiedDateTime": it.get("lastModifiedDateTime"),
        "webUrl": it.get("webUrl"),
    }
