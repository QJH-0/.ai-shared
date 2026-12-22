"""m365_files_commands.py — `m365 files ...` registration and dispatch.

Thin wiring layer: parse args, resolve auth + drive base, call the focused
module (crud / transfer / sharing), emit JSON. Keeps business logic out of the
CLI so each module stays testable and small.

The OneDrive files domain is split by responsibility across flat modules:
  m365_files_drive      resolve the user's OneDrive (or explicit drive id) + item refs
  m365_files_crud       list / stat / mkdir / delete / move / rename / copy
  m365_files_transfer   upload (small + chunked) / download
  m365_files_sharing    sharing links / search / recent / shared-with-me
  m365_files_artifacts  default output folder for newly generated files
"""

from __future__ import annotations

import argparse

import m365_core_auth as auth, m365_core_config as config
from m365_core_output import emit_json, info
import m365_files_artifacts as artifacts, m365_files_crud as crud, m365_files_drive as drive, m365_files_sharing as sharing, m365_files_transfer as transfer


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("files", help="OneDrive files (SharePoint disabled).")
    sub = p.add_subparsers(dest="action", required=True)

    def add_target(sp: argparse.ArgumentParser, *, need_item: bool = True) -> None:
        """Common flags: which drive, and which item within it."""
        sp.add_argument("--site", default=None,
                        help="SharePoint site (disabled; use OneDrive or --drive-id).")
        sp.add_argument("--drive-id", default=None, help="Explicit drive/library id.")
        if need_item:
            sp.add_argument("--path", default=None, help="Item path within the drive.")
            sp.add_argument("--id", dest="item_id", default=None, help="Item id (alternative to --path).")

    # pick
    s = sub.add_parser("pick", help="[disabled] Microsoft File Picker.")
    s.add_argument("--base-url", default=None,
                   help="OneDrive web URL (default: discover your OneDrive).")
    s.add_argument("--entry", default="auto", choices=["auto", "onedrive", "sharepoint"])
    s.add_argument("--mode", default="files", choices=["files", "folders", "all"])
    s.add_argument("--select", default="single", choices=["single", "multiple"])
    s.add_argument("--filter", dest="filters", action="append", default=None,
                   help="Repeatable extension filter such as .docx, .xlsx, or .pdf.")
    s.add_argument("--access", default="read", choices=["read", "read-write"])
    s.add_argument("--download-url", action="store_true",
                   help="Ask the picker to include download URLs when supported.")
    s.add_argument("--timeout", type=int, default=300)
    s.set_defaults(func=_disabled_picker)

    # output
    s = sub.add_parser("output", help="Default OneDrive output folder for new files.")
    out = s.add_subparsers(dest="output_action", required=True)
    o = out.add_parser("ensure", help="Create the default output folder if missing.")
    o.add_argument("--folder-name", default=artifacts.DEFAULT_OUTPUT_FOLDER)
    o.set_defaults(func=_output_ensure)
    o = out.add_parser("upload", help="Upload a newly generated file to the default output folder.")
    o.add_argument("--file", required=True, help="Local file to upload.")
    o.add_argument("--name", default=None, help="Remote file name (default: local basename).")
    o.add_argument("--folder-name", default=artifacts.DEFAULT_OUTPUT_FOLDER)
    o.add_argument("--conflict", default="rename", choices=["fail", "replace", "rename"])
    o.set_defaults(func=_output_upload)

    # list
    s = sub.add_parser("list", help="List children of a folder.")
    add_target(s)
    s.add_argument("--limit", type=int, default=None)
    s.set_defaults(func=_list)

    # stat
    s = sub.add_parser("stat", help="Show metadata of an item.")
    add_target(s)
    s.set_defaults(func=_stat)

    # mkdir
    s = sub.add_parser("mkdir", help="Create a folder.")
    add_target(s, need_item=False)
    s.add_argument("--parent-path", default=None, help="Parent folder path (default: root).")
    s.add_argument("--parent-id", default=None, help="Parent folder id.")
    s.add_argument("--name", required=True, help="New folder name.")
    s.add_argument("--conflict", default="fail", choices=["fail", "replace", "rename"])
    s.set_defaults(func=_mkdir)

    # upload
    s = sub.add_parser("upload", help="Upload a local file (auto small/chunked).")
    add_target(s, need_item=False)
    s.add_argument("--file", required=True, help="Local file to upload.")
    s.add_argument("--to", dest="remote_path", required=True, help="Destination path in the drive.")
    s.add_argument("--conflict", default="replace", choices=["fail", "replace", "rename"])
    s.set_defaults(func=_upload)

    # download
    s = sub.add_parser("download", help="Download an item to a local file.")
    add_target(s)
    s.add_argument("--output", required=True, help="Local output path.")
    s.set_defaults(func=_download)

    # delete
    s = sub.add_parser("delete", help="Delete an item.")
    add_target(s)
    s.set_defaults(func=_delete)

    # rename
    s = sub.add_parser("rename", help="Rename an item.")
    add_target(s)
    s.add_argument("--new-name", required=True)
    s.set_defaults(func=_rename)

    # move
    s = sub.add_parser("move", help="Move an item under a new parent folder.")
    add_target(s)
    s.add_argument("--new-parent-id", required=True, help="Destination folder item id.")
    s.add_argument("--new-name", default=None)
    s.set_defaults(func=_move)

    # copy
    s = sub.add_parser("copy", help="Copy an item (async).")
    add_target(s)
    s.add_argument("--new-parent-id", default=None)
    s.add_argument("--new-name", default=None)
    s.set_defaults(func=_copy)

    # share
    s = sub.add_parser("share", help="Create a sharing link.")
    add_target(s)
    s.add_argument("--link-type", default="view", choices=["view", "edit", "embed"])
    s.add_argument("--scope", default="organization", choices=["anonymous", "organization"])
    s.set_defaults(func=_share)

    # search
    s = sub.add_parser("search", help="Search the drive.")
    add_target(s, need_item=False)
    s.add_argument("--query", required=True)
    s.add_argument("--limit", type=int, default=50)
    s.set_defaults(func=_search)

    # recent
    s = sub.add_parser("recent", help="Recently used files (your OneDrive).")
    s.add_argument("--limit", type=int, default=25)
    s.set_defaults(func=_recent)

    # shared-with-me
    s = sub.add_parser("shared-with-me", help="Files shared with you.")
    s.add_argument("--limit", type=int, default=50)
    s.set_defaults(func=_shared)

    # sites
    s = sub.add_parser("sites", help="[disabled] Search SharePoint sites.")
    s.add_argument("--query", required=True)
    s.add_argument("--limit", type=int, default=25)
    s.set_defaults(func=_disabled_sharepoint)

    # drives
    s = sub.add_parser("drives", help="[disabled] List SharePoint document libraries.")
    s.add_argument("--site", required=True, help="SharePoint site 'host:/sites/path'.")
    s.add_argument("--limit", type=int, default=50)
    s.set_defaults(func=_disabled_sharepoint)

    # raw
    s = sub.add_parser("raw", help="[disabled] Arbitrary Graph call.")
    s.add_argument("--method", default="GET")
    s.add_argument("--path", required=True, help="Leading-slash Graph path, e.g. /me/drive/root/children.")
    s.add_argument("--data", default=None, help="JSON string body (for POST/PATCH/PUT).")
    s.set_defaults(func=_disabled_raw)


# --- dispatch helpers -------------------------------------------------------
def _token(
    args: argparse.Namespace | None = None, *, capability: str = "files_read"
):
    if args is not None and getattr(args, "site", None):
        raise config.UnsupportedCapability(
            "SharePoint site targeting is disabled because the configured "
            "permission set does not include Sites.*."
        )
    return auth.get_token(
        scopes=config.scopes_for(capability),
        allow_interactive=False,
        allow_incremental_consent=True,
    )


def _base(args, token):
    return drive.resolve_base(token, site=args.site, drive_id=args.drive_id)


# --- handlers ---------------------------------------------------------------
def _output_ensure(args):
    t = _token(args, capability="files_write"); emit_json(artifacts.ensure_output_folder(t, folder_name=args.folder_name)); return 0


def _output_upload(args):
    t = _token(args, capability="files_write"); info(f"Uploading new file {args.file} -> OneDrive/{args.folder_name}"); emit_json(artifacts.upload_new_file(t, local_file=args.file, name=args.name, folder_name=args.folder_name, conflict=args.conflict)); return 0


def _list(args):
    t = _token(args); emit_json(crud.list_children(t, _base(args, t), path=args.path, item_id=args.item_id, limit=args.limit)); return 0

def _stat(args):
    t = _token(args); emit_json(crud.stat(t, _base(args, t), path=args.path, item_id=args.item_id)); return 0

def _mkdir(args):
    t = _token(args, capability="files_write"); emit_json(crud.mkdir(t, _base(args, t), parent_path=args.parent_path, parent_id=args.parent_id, name=args.name, conflict=args.conflict)); return 0

def _upload(args):
    t = _token(args, capability="files_write"); info(f"Uploading {args.file} -> {args.remote_path}"); emit_json(transfer.upload(t, _base(args, t), local_file=args.file, remote_path=args.remote_path, conflict=args.conflict)); return 0

def _download(args):
    t = _token(args); emit_json(transfer.download(t, _base(args, t), path=args.path, item_id=args.item_id, output=args.output)); return 0

def _delete(args):
    t = _token(args, capability="files_write"); emit_json(crud.delete(t, _base(args, t), path=args.path, item_id=args.item_id)); return 0

def _rename(args):
    t = _token(args, capability="files_write"); emit_json(crud.rename(t, _base(args, t), path=args.path, item_id=args.item_id, new_name=args.new_name)); return 0

def _move(args):
    t = _token(args, capability="files_write"); emit_json(crud.move(t, _base(args, t), path=args.path, item_id=args.item_id, new_parent_id=args.new_parent_id, new_name=args.new_name)); return 0

def _copy(args):
    t = _token(args, capability="files_write"); emit_json(crud.copy(t, _base(args, t), path=args.path, item_id=args.item_id, new_parent_id=args.new_parent_id, new_name=args.new_name)); return 0

def _share(args):
    t = _token(args, capability="files_write"); emit_json(sharing.create_link(t, _base(args, t), path=args.path, item_id=args.item_id, link_type=args.link_type, scope=args.scope)); return 0

def _search(args):
    t = _token(args); emit_json(sharing.search(t, _base(args, t), query=args.query, limit=args.limit)); return 0

def _recent(args):
    t = _token(args); emit_json(sharing.recent(t, limit=args.limit)); return 0

def _shared(args):
    t = _token(args, capability="files_read_all"); emit_json(sharing.shared_with_me(t, limit=args.limit)); return 0


def _disabled_sharepoint(_args):
    raise config.UnsupportedCapability(
        "SharePoint site discovery is disabled because the configured "
        "permission set does not include Sites.*."
    )


def _disabled_picker(_args):
    raise config.UnsupportedCapability(
        "The Microsoft File Picker is disabled: it requests a SharePoint "
        "resource scope outside the provider-approved Microsoft Graph list. "
        "Use OneDrive list, stat, search, recent, or shared-with-me instead."
    )


def _disabled_raw(_args):
    raise config.UnsupportedCapability(
        "The raw Graph passthrough is disabled so the Skill can request only "
        "the provider-approved permission set."
    )
