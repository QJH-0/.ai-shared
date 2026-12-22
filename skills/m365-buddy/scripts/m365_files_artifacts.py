"""m365_files_artifacts.py — Default OneDrive location for newly generated files.

This is not a discovery cache. It is only the default output location for new
files the assistant creates when the user did not specify a destination.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import m365_core_graph as graph
import m365_files_drive as drive, m365_files_transfer as transfer

DEFAULT_OUTPUT_FOLDER = "Tencent Buddy File"
ONEDRIVE_BASE = "/me/drive"


def ensure_output_folder(token: str, *, folder_name: str = DEFAULT_OUTPUT_FOLDER) -> dict:
    """Ensure the default output folder exists in the user's OneDrive root."""
    clean = _clean_folder_name(folder_name)
    encoded = quote(clean, safe="")
    try:
        item = graph.get_json(f"{ONEDRIVE_BASE}/root:/{encoded}:", token)
    except graph.GraphError as e:
        if e.status != 404:
            raise
        item = _create_root_folder(token, clean)
    if "folder" not in item:
        raise graph.GraphError(409, f"OneDrive root item exists but is not a folder: {clean}")
    summary = drive.summarize_item(item)
    summary["path"] = clean
    return summary


def upload_new_file(
    token: str,
    *,
    local_file: str,
    name: str | None = None,
    folder_name: str = DEFAULT_OUTPUT_FOLDER,
    conflict: str = "rename",
) -> dict:
    """Upload a newly generated file to the default output folder."""
    folder = ensure_output_folder(token, folder_name=folder_name)
    remote_name = _clean_file_name(name or Path(local_file).name)
    remote_path = f"{folder['path']}/{remote_name}"
    item = transfer.upload(
        token,
        ONEDRIVE_BASE,
        local_file=local_file,
        remote_path=remote_path,
        conflict=conflict,
    )
    return {
        "defaultOutput": True,
        "outputFolder": folder,
        "remotePath": remote_path,
        "item": item,
        "rule": "New files default to OneDrive / Tencent Buddy File unless the user specifies another destination.",
    }


def _create_root_folder(token: str, name: str) -> dict:
    body = {
        "name": name,
        "folder": {},
        "@microsoft.graph.conflictBehavior": "fail",
    }
    return graph.ok(graph.request("POST", f"{ONEDRIVE_BASE}/root/children", token, json=body)).json()


def _clean_folder_name(name: str) -> str:
    clean = name.strip().strip("/")
    if not clean or "/" in clean or "\\" in clean:
        raise graph.GraphError(0, "Output folder name must be a single OneDrive folder name.")
    return clean


def _clean_file_name(name: str) -> str:
    clean = name.strip().strip("/")
    if not clean or "/" in clean or "\\" in clean:
        raise graph.GraphError(0, "Output file name must be a single file name, not a path.")
    return clean
