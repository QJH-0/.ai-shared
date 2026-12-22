"""m365_excel_commands.py — `m365 excel ...` registration and dispatch.

Native Microsoft Graph Excel workbook operations. Supported Graph endpoints for
`.xlsx` files in OneDrive for Business:
  worksheets  GET   /drive/items/{id}/workbook/worksheets
  session     POST  /drive/items/{id}/workbook/createSession
  read        GET   /drive/items/{id}/workbook/worksheets('Sheet1')/range(address='A1:C5')
  write       PATCH /drive/items/{id}/workbook/worksheets('Sheet1')/range(address='A1:C5')

Prefer these native APIs for simple cell, row, column, range, and formula edits.
Use the file download/edit/upload fallback only when the workbook task is too
complex for Graph range or table operations.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import m365_core_auth as auth, m365_core_config as config
from m365_core_output import emit_json, info
import m365_excel_service as service
import m365_files_drive as drive


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("excel", help="Excel native workbook range operations.")
    sub = p.add_subparsers(dest="action", required=True)

    s = sub.add_parser("worksheets", help="List workbook worksheets.")
    _add_target(s)
    s.set_defaults(func=_worksheets)

    s = sub.add_parser("session", help="Create a workbook session for repeated operations.")
    _add_target(s)
    mode = s.add_mutually_exclusive_group()
    mode.add_argument("--persist", dest="persist", action="store_true", default=True,
                      help="Persist changes to the workbook (default).")
    mode.add_argument("--no-persist", dest="persist", action="store_false",
                      help="Create a temporary non-persistent session.")
    s.set_defaults(func=_session)

    s = sub.add_parser("read", help="Read a worksheet range by A1 address or row/column.")
    _add_target(s)
    _add_range_selector(s)
    s.add_argument("--sheet", required=True, help="Worksheet name or id.")
    s.add_argument("--session-id", default=None)
    s.set_defaults(func=_read)

    s = sub.add_parser("write", help="Patch a worksheet range natively through Graph.")
    _add_target(s)
    _add_range_selector(s)
    s.add_argument("--sheet", required=True, help="Worksheet name or id.")
    s.add_argument("--session-id", default=None)
    values = s.add_mutually_exclusive_group()
    values.add_argument("--value", default=None, help="Single cell value, parsed as JSON when possible.")
    values.add_argument("--values", default=None, help="JSON value matrix, e.g. '[[1],[2]]'.")
    values.add_argument("--values-file", default=None, help="File containing a JSON value matrix.")
    formulas = s.add_mutually_exclusive_group()
    formulas.add_argument("--formulas", default=None, help="JSON formula matrix.")
    formulas.add_argument("--formulas-file", default=None, help="File containing a JSON formula matrix.")
    formats = s.add_mutually_exclusive_group()
    formats.add_argument("--number-format", default=None, help="JSON number format matrix.")
    formats.add_argument("--number-format-file", default=None, help="File containing a JSON number format matrix.")
    s.set_defaults(func=_write)


def _add_target(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--site", default=None,
                        help="SharePoint site (disabled; use OneDrive or --drive-id).")
    parser.add_argument("--drive-id", default=None, help="Explicit drive/library id.")
    item = parser.add_mutually_exclusive_group(required=True)
    item.add_argument("--path", default=None, help="Workbook path within the drive.")
    item.add_argument("--id", dest="item_id", default=None, help="Workbook driveItem id.")


def _add_range_selector(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--address", default=None, help="A1 range address, e.g. A1:F20.")
    parser.add_argument("--row", type=int, default=None, help="1-based start row, used with --column.")
    parser.add_argument("--column", type=int, default=None, help="1-based start column, used with --row.")
    parser.add_argument("--rows", type=int, default=1, help="Row count for row/column addressing.")
    parser.add_argument("--columns", type=int, default=1, help="Column count for row/column addressing.")


def _token(args: argparse.Namespace | None = None) -> str:
    if args is not None and getattr(args, "site", None):
        raise config.UnsupportedCapability(
            "Excel SharePoint targeting is disabled because the configured "
            "permission set does not include Sites.*."
        )
    return auth.get_token(
        scopes=config.scopes_for("excel"),
        allow_interactive=False,
        allow_incremental_consent=True,
    )


def _base(args: argparse.Namespace, token: str) -> str:
    return drive.resolve_base(token, site=args.site, drive_id=args.drive_id)


def _address(args: argparse.Namespace) -> str:
    if args.address:
        if args.row is not None or args.column is not None:
            raise ValueError("Use either --address or --row/--column, not both.")
        return args.address
    if args.row is None or args.column is None:
        raise ValueError("Provide --address, or provide both --row and --column.")
    return service.address_from_coordinates(
        args.row,
        args.column,
        rows=args.rows,
        columns=args.columns,
    )


def _json_arg(value: str | None, file_path: str | None = None) -> Any:
    if file_path:
        value = Path(file_path).expanduser().read_text(encoding="utf-8")
    if value is None:
        return None
    return json.loads(value)


def _single_value(value: str | None) -> Any:
    if value is None:
        return None
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        parsed = value
    return [[parsed]]


def _input_error(exc: ValueError | json.JSONDecodeError) -> int:
    info(str(exc))
    return 2


def _worksheets(args: argparse.Namespace) -> int:
    t = _token(args)
    emit_json(service.list_worksheets(t, _base(args, t), path=args.path, item_id=args.item_id))
    return 0


def _session(args: argparse.Namespace) -> int:
    t = _token(args)
    emit_json(service.create_session(
        t,
        _base(args, t),
        path=args.path,
        item_id=args.item_id,
        persist_changes=args.persist,
    ))
    return 0


def _read(args: argparse.Namespace) -> int:
    try:
        address = _address(args)
    except ValueError as exc:
        return _input_error(exc)
    t = _token(args)
    emit_json(service.read_range(
        t,
        _base(args, t),
        path=args.path,
        item_id=args.item_id,
        sheet=args.sheet,
        address=address,
        session_id=args.session_id,
    ))
    return 0


def _write(args: argparse.Namespace) -> int:
    try:
        address = _address(args)
        values = _single_value(args.value)
        if values is None:
            values = _json_arg(args.values, args.values_file)
        formulas = _json_arg(args.formulas, args.formulas_file)
        number_format = _json_arg(args.number_format, args.number_format_file)
    except (ValueError, json.JSONDecodeError) as exc:
        return _input_error(exc)
    t = _token(args)
    try:
        emit_json(service.update_range(
            t,
            _base(args, t),
            path=args.path,
            item_id=args.item_id,
            sheet=args.sheet,
            address=address,
            values=values,
            formulas=formulas,
            number_format=number_format,
            session_id=args.session_id,
        ))
    except ValueError as exc:
        return _input_error(exc)
    return 0
