"""m365_docs_commands.py — `m365 docs ...` Word / PowerPoint round-trip commands.

Graph has no rich content-level API for Word/PPT. This domain handles the
Microsoft 365 wrapper and local first-party operations:

  1. download the file       GET /drive/items/{id}/content   (reuse m365_files_*)
  2. edit locally            python-docx (.docx) / python-pptx (.pptx)
  3. validate locally        OOXML ZIP sanity checks
  4. upload back over it     PUT .../content                 (reuse m365_files_*)

For complex authoring beyond the built-in CLI flags, the assistant should use the
specialized docx/pptx skills on the downloaded local file, then upload the result
with this domain or the `files` domain.
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import m365_core_auth as auth, m365_core_config as config
from m365_core_output import emit_json, info
import m365_docs_service as service
import m365_files_artifacts as artifacts, m365_files_drive as drive, m365_files_transfer as transfer


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("docs", help="Word / PowerPoint generate and edit.")
    sub = p.add_subparsers(dest="action", required=True)

    s = sub.add_parser("generate-docx", help="Build a Word document locally and upload it.")
    _add_generate_target(s)
    _add_docx_content(s, require_title=True)
    s.add_argument("--heading", action="append", default=None)
    s.add_argument("--bullet", action="append", default=None)
    s.set_defaults(func=_generate_docx)

    s = sub.add_parser("edit-docx", help="Download, edit, validate, and upload a .docx.")
    _add_source_target(s)
    _add_edit_output(s)
    _add_replacements(s)
    append = s.add_mutually_exclusive_group()
    append.add_argument("--append-text", default=None)
    append.add_argument("--append-file", default=None)
    s.set_defaults(func=_edit_docx)

    s = sub.add_parser("generate-pptx", help="Build a PowerPoint deck locally and upload it.")
    _add_generate_target(s)
    s.add_argument("--title", required=True)
    s.add_argument("--subtitle", default=None)
    _add_body(s)
    s.add_argument("--slide", action="append", default=None, help="Repeat as 'Title|Body'.")
    s.set_defaults(func=_generate_pptx)

    s = sub.add_parser("edit-pptx", help="Download, edit, validate, and upload a .pptx.")
    _add_source_target(s)
    _add_edit_output(s)
    _add_replacements(s)
    s.add_argument("--append-slide", action="append", default=None, help="Repeat as 'Title|Body'.")
    s.set_defaults(func=_edit_pptx)


def _add_generate_target(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--site", default=None,
                        help="SharePoint site (disabled; use OneDrive or --drive-id).")
    parser.add_argument("--drive-id", default=None, help="Explicit drive/library id for --to.")
    parser.add_argument("--to", default=None, help="Destination path in the target drive.")
    parser.add_argument("--name", default=None, help="Output file name for default output folder.")
    parser.add_argument("--folder-name", default=artifacts.DEFAULT_OUTPUT_FOLDER)
    parser.add_argument("--conflict", default="rename", choices=["fail", "replace", "rename"])
    parser.add_argument("--local-output", default=None, help="Keep or write the local generated file here.")
    parser.add_argument("--no-upload", action="store_true", help="Generate locally only; requires --local-output.")


def _add_source_target(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--site", default=None,
                        help="SharePoint site (disabled; use OneDrive or --drive-id).")
    parser.add_argument("--drive-id", default=None, help="Explicit drive/library id.")
    item = parser.add_mutually_exclusive_group(required=True)
    item.add_argument("--path", default=None, help="Source file path within the drive.")
    item.add_argument("--id", dest="item_id", default=None, help="Source driveItem id.")


def _add_edit_output(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--to", default=None, help="Upload edited copy to this path instead of replacing source.")
    parser.add_argument("--local-output", default=None, help="Keep or write the edited local file here.")
    parser.add_argument("--no-upload", action="store_true", help="Download and edit locally only; requires --local-output.")
    parser.add_argument("--conflict", default="replace", choices=["fail", "replace", "rename"])


def _add_docx_content(parser: argparse.ArgumentParser, *, require_title: bool) -> None:
    parser.add_argument("--title", required=require_title)
    _add_body(parser)


def _add_body(parser: argparse.ArgumentParser) -> None:
    body = parser.add_mutually_exclusive_group()
    body.add_argument("--body", default=None)
    body.add_argument("--body-file", default=None)


def _add_replacements(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--replace", action="append", default=None,
                        help="Repeat as OLD=NEW. The first '=' separates old and new text.")


def _token(args: argparse.Namespace | None = None) -> str:
    if args is not None and getattr(args, "site", None):
        raise config.UnsupportedCapability(
            "Word/PowerPoint SharePoint targeting is disabled because the "
            "configured permission set does not include Sites.*."
        )
    return auth.get_token(
        scopes=config.scopes_for("docs"),
        allow_interactive=False,
        allow_incremental_consent=True,
    )


def _base(args: argparse.Namespace, token: str) -> str:
    return drive.resolve_base(token, site=args.site, drive_id=args.drive_id)


def _body(args: argparse.Namespace) -> str | None:
    if getattr(args, "body_file", None):
        return Path(args.body_file).expanduser().read_text(encoding="utf-8")
    return getattr(args, "body", None)


def _append_text(args: argparse.Namespace) -> str | None:
    if getattr(args, "append_file", None):
        return Path(args.append_file).expanduser().read_text(encoding="utf-8")
    return getattr(args, "append_text", None)


def _replacements(args: argparse.Namespace) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for value in args.replace or []:
        old, sep, new = value.partition("=")
        if not sep or not old:
            raise ValueError("Replacement values must use OLD=NEW with a non-empty OLD.")
        parsed[old] = new
    return parsed


def _input_error(exc: Exception) -> int:
    info(str(exc))
    return 2


def _generate_docx(args: argparse.Namespace) -> int:
    try:
        local = _local_output(args, service.default_name(args.title, service.DOCX_SUFFIX))
        with _work_file(local, service.DOCX_SUFFIX) as output:
            result = service.create_docx(
                str(output),
                title=args.title,
                body=_body(args),
                headings=args.heading,
                bullets=args.bullet,
            )
            result["upload"] = _upload_generated(
                args,
                output,
                service.default_name(args.title, service.DOCX_SUFFIX),
            )
            emit_json(result)
    except (ImportError, ValueError) as exc:
        return _input_error(exc)
    return 0


def _edit_docx(args: argparse.Namespace) -> int:
    try:
        _require_edit(args)
        emit_json(_edit_roundtrip(args, service.DOCX_SUFFIX, service.edit_docx, _append_text(args)))
    except (ImportError, ValueError) as exc:
        return _input_error(exc)
    return 0


def _generate_pptx(args: argparse.Namespace) -> int:
    try:
        slides = service.parse_slides(args.slide)
        if _body(args):
            slides.insert(0, ("Overview", _body(args) or ""))
        local = _local_output(args, service.default_name(args.title, service.PPTX_SUFFIX))
        with _work_file(local, service.PPTX_SUFFIX) as output:
            result = service.create_pptx(
                str(output),
                title=args.title,
                subtitle=args.subtitle,
                slides=slides,
            )
            result["upload"] = _upload_generated(
                args,
                output,
                service.default_name(args.title, service.PPTX_SUFFIX),
            )
            emit_json(result)
    except (ImportError, ValueError) as exc:
        return _input_error(exc)
    return 0


def _edit_pptx(args: argparse.Namespace) -> int:
    try:
        _require_edit(args, allow_append_slide=True)
        append_slides = service.parse_slides(args.append_slide)
        emit_json(_edit_roundtrip(args, service.PPTX_SUFFIX, service.edit_pptx, append_slides))
    except (ImportError, ValueError) as exc:
        return _input_error(exc)
    return 0


def _upload_generated(args: argparse.Namespace, output: Path, default_name: str) -> dict:
    if args.no_upload:
        return {"uploaded": False, "reason": "--no-upload"}
    token = _token(args)
    if args.to:
        info(f"Uploading generated file -> {args.to}")
        return transfer.upload(token, _base(args, token), local_file=str(output),
                               remote_path=args.to, conflict=args.conflict)
    name = args.name or default_name
    info(f"Uploading generated file -> OneDrive/{args.folder_name}")
    return artifacts.upload_new_file(
        token,
        local_file=str(output),
        name=name,
        folder_name=args.folder_name,
        conflict=args.conflict,
    )


def _edit_roundtrip(args: argparse.Namespace, suffix: str, editor, append) -> dict:
    if args.no_upload and not args.local_output:
        raise ValueError("--no-upload requires --local-output.")
    token = _token(args)
    base = _base(args, token)
    with tempfile.TemporaryDirectory(prefix="m365-docs-") as work:
        source = Path(work) / _source_name(args, suffix)
        edited = Path(args.local_output).expanduser() if args.local_output else Path(work) / f"edited{suffix}"
        download = transfer.download(token, base, path=args.path, item_id=args.item_id, output=str(source))
        if suffix == service.DOCX_SUFFIX:
            result = editor(
                str(source),
                str(edited),
                replacements=_replacements(args),
                append_text=append,
            )
        else:
            result = editor(
                str(source),
                str(edited),
                replacements=_replacements(args),
                append_slides=append,
            )
        result["download"] = download
        result["upload"] = _upload_edited(args, token, base, edited)
        return result


def _upload_edited(args: argparse.Namespace, token: str, base: str, edited: Path) -> dict:
    if args.no_upload:
        return {"uploaded": False, "reason": "--no-upload"}
    if args.to:
        info(f"Uploading edited copy -> {args.to}")
        return transfer.upload(token, base, local_file=str(edited), remote_path=args.to,
                               conflict=args.conflict)
    info("Uploading edited file over original item")
    return transfer.replace_content(token, base, local_file=str(edited), path=args.path,
                                    item_id=args.item_id, conflict=args.conflict)


def _require_edit(args: argparse.Namespace, *, allow_append_slide: bool = False) -> None:
    has_replace = bool(args.replace)
    has_append = bool(getattr(args, "append_text", None) or getattr(args, "append_file", None))
    has_append_slide = bool(getattr(args, "append_slide", None)) if allow_append_slide else False
    if not (has_replace or has_append or has_append_slide):
        raise ValueError("Provide --replace, an append option, or both.")


def _local_output(args: argparse.Namespace, default_name: str) -> Path | None:
    if args.no_upload and not args.local_output:
        raise ValueError("--no-upload requires --local-output.")
    return Path(args.local_output).expanduser() if args.local_output else None


class _work_file:
    def __init__(self, local_output: Path | None, suffix: str):
        self.local_output = local_output
        self.suffix = suffix
        self.tmp: tempfile.TemporaryDirectory | None = None

    def __enter__(self) -> Path:
        if self.local_output:
            return self.local_output
        self.tmp = tempfile.TemporaryDirectory(prefix="m365-docs-")
        return Path(self.tmp.name) / f"generated{self.suffix}"

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.tmp:
            self.tmp.cleanup()


def _source_name(args: argparse.Namespace, suffix: str) -> str:
    if args.path:
        name = Path(args.path).name
        return name if name.lower().endswith(suffix) else f"source{suffix}"
    return f"source-{args.item_id}{suffix}"
