"""m365_files_transfer.py — Upload and download drive items.

Upload automatically picks the right mechanism by size:
  <= 4 MiB   simple PUT to .../content
  >  4 MiB   createUploadSession + chunked PUT (chunks are multiples of 320 KiB
             as Graph requires; the upload URL is pre-authed so no bearer header)

Download streams the item content to a local file (Graph 302-redirects to a
short-lived storage URL; requests drops the auth header on the host change).
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

import requests

import m365_core_graph as graph
import m365_files_drive as drive

SIMPLE_LIMIT = 4 * 1024 * 1024          # 4 MiB
CHUNK_SIZE = 10 * 1024 * 1024           # 10 MiB (multiple of 320 KiB)


def upload(token: str, base: str, *, local_file: str, remote_path: str,
           conflict: str = "replace") -> dict:
    """Upload a local file to `remote_path` (path within the drive)."""
    src = _local_file(local_file)
    size = src.stat().st_size
    clean = remote_path.strip("/")
    if size <= SIMPLE_LIMIT:
        return _upload_simple(token, base, src, clean, conflict)
    return _upload_large(token, base, src, clean, conflict, size)


def replace_content(token: str, base: str, *, local_file: str, path: str | None = None,
                    item_id: str | None = None, conflict: str = "replace") -> dict:
    """Replace an existing drive item's content by path or item id."""
    src = _local_file(local_file)
    size = src.stat().st_size
    item = drive.item_ref(base, path=path, item_id=item_id)
    if size <= SIMPLE_LIMIT:
        return _replace_simple(token, item, src, conflict)
    return _replace_large(token, item, src, conflict, size)


def _local_file(local_file: str) -> Path:
    src = Path(os.path.expanduser(local_file)).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Local file not found: {src}")
    return src


def _upload_simple(token: str, base: str, src: Path, remote: str, conflict: str) -> dict:
    encoded = quote(remote, safe="/")
    url = f"{base}/root:/{encoded}:/content"
    params = {"@microsoft.graph.conflictBehavior": conflict}
    with src.open("rb") as fh:
        resp = graph.ok(graph.request(
            "PUT", url, token, params=params, data=fh.read(),
            headers={"Content-Type": "application/octet-stream"},
        ))
    return {"uploaded": True, "mode": "simple", **drive.summarize_item(resp.json())}


def _upload_large(token: str, base: str, src: Path, remote: str, conflict: str, size: int) -> dict:
    encoded = quote(remote, safe="/")
    return _upload_session(
        token,
        f"{base}/root:/{encoded}:/createUploadSession",
        src,
        conflict,
        size,
    )


def _replace_simple(token: str, item: str, src: Path, conflict: str) -> dict:
    params = {"@microsoft.graph.conflictBehavior": conflict}
    with src.open("rb") as fh:
        resp = graph.ok(graph.request(
            "PUT",
            item + "/content",
            token,
            params=params,
            data=fh.read(),
            headers={"Content-Type": "application/octet-stream"},
        ))
    return {"uploaded": True, "mode": "simple", **drive.summarize_item(resp.json())}


def _replace_large(token: str, item: str, src: Path, conflict: str, size: int) -> dict:
    return _upload_session(token, item + "/createUploadSession", src, conflict, size)


def _upload_session(token: str, session_url: str, src: Path, conflict: str, size: int) -> dict:
    body = {"item": {"@microsoft.graph.conflictBehavior": conflict}}
    session = graph.ok(graph.request("POST", session_url, token, json=body)).json()
    upload_url = session["uploadUrl"]  # pre-authed; do NOT send bearer here

    with src.open("rb") as fh:
        start = 0
        last_json: dict = {}
        while start < size:
            chunk = fh.read(CHUNK_SIZE)
            end = start + len(chunk) - 1
            headers = {
                "Content-Length": str(len(chunk)),
                "Content-Range": f"bytes {start}-{end}/{size}",
            }
            r = requests.put(upload_url, data=chunk, headers=headers, timeout=300)
            if r.status_code not in (200, 201, 202):
                raise graph.GraphError(r.status_code,
                                       f"Chunk upload failed at {start}-{end}: {r.text}")
            if r.status_code in (200, 201):
                last_json = r.json()
            start = end + 1

    return {"uploaded": True, "mode": "chunked", "bytes": size,
            **(drive.summarize_item(last_json) if last_json else {})}


def download(token: str, base: str, *, path: str | None, item_id: str | None,
             output: str) -> dict:
    """Download an item's content to a local path."""
    url = drive.item_ref(base, path=path, item_id=item_id) + "/content"
    resp = graph.ok(graph.request("GET", url, token, stream=True))
    out = Path(os.path.expanduser(output)).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with out.open("wb") as fh:
        for chunk in resp.iter_content(chunk_size=1024 * 256):
            if chunk:
                fh.write(chunk)
                total += len(chunk)
    return {"downloaded": True, "output": str(out), "bytes": total}
