"""m365_excel_service.py — Native Microsoft Graph Excel workbook operations."""

from __future__ import annotations

from typing import Any

import m365_core_graph as graph
import m365_files_drive as drive


def list_worksheets(token: str, base: str, *, path: str | None, item_id: str | None,
                    session_id: str | None = None) -> list[dict]:
    url = _workbook_ref(base, path=path, item_id=item_id) + "/worksheets"
    data = graph.paged(url, token, params={"$top": 200}, limit=None)
    return [_summarize_sheet(sheet) for sheet in data]


def create_session(token: str, base: str, *, path: str | None, item_id: str | None,
                   persist_changes: bool = True) -> dict:
    url = _workbook_ref(base, path=path, item_id=item_id) + "/createSession"
    body = {"persistChanges": persist_changes}
    data = graph.ok(graph.request("POST", url, token, json=body)).json()
    return {
        "id": data.get("id"),
        "persistChanges": persist_changes,
        "header": "workbook-session-id",
        "note": "Pass this id as --session-id for subsequent excel read/write calls.",
    }


def read_range(token: str, base: str, *, path: str | None, item_id: str | None,
               sheet: str, address: str, session_id: str | None = None) -> dict:
    url = _range_ref(base, path=path, item_id=item_id, sheet=sheet, address=address)
    data = graph.get_json(url, token, params=None) if not session_id else graph.ok(
        graph.request("GET", url, token, headers=_session_headers(session_id))
    ).json()
    return _compact_range(data)


def update_range(token: str, base: str, *, path: str | None, item_id: str | None,
                 sheet: str, address: str, values: Any = None, formulas: Any = None,
                 number_format: Any = None, session_id: str | None = None) -> dict:
    body: dict[str, Any] = {}
    if values is not None:
        body["values"] = values
    if formulas is not None:
        body["formulas"] = formulas
    if number_format is not None:
        body["numberFormat"] = number_format
    if not body:
        raise ValueError("Provide at least one of values, formulas, or number format.")
    _reject_unbounded_write(address)
    url = _range_ref(base, path=path, item_id=item_id, sheet=sheet, address=address)
    data = graph.ok(graph.request(
        "PATCH",
        url,
        token,
        json=body,
        headers=_session_headers(session_id),
    )).json()
    result = _compact_range(data)
    result["updated"] = True
    result["requestedAddress"] = address
    result["properties"] = sorted(body.keys())
    return result


def address_from_coordinates(row: int, column: int, *, rows: int = 1, columns: int = 1) -> str:
    if row < 1 or column < 1 or rows < 1 or columns < 1:
        raise ValueError("row, column, rows, and columns must be positive integers.")
    start = f"{_column_name(column)}{row}"
    if rows == 1 and columns == 1:
        return start
    end = f"{_column_name(column + columns - 1)}{row + rows - 1}"
    return f"{start}:{end}"


def _workbook_ref(base: str, *, path: str | None, item_id: str | None) -> str:
    return drive.item_ref(base, path=path, item_id=item_id) + "/workbook"


def _range_ref(base: str, *, path: str | None, item_id: str | None,
               sheet: str, address: str) -> str:
    return (
        _workbook_ref(base, path=path, item_id=item_id)
        + f"/worksheets({_odata_string(sheet)})/range(address={_odata_string(address)})"
    )


def _odata_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _session_headers(session_id: str | None) -> dict | None:
    if not session_id:
        return None
    return {"workbook-session-id": session_id}


def _summarize_sheet(sheet: dict) -> dict:
    return {
        "id": sheet.get("id"),
        "name": sheet.get("name"),
        "position": sheet.get("position"),
        "visibility": sheet.get("visibility"),
    }


def _compact_range(data: dict) -> dict:
    keys = [
        "address",
        "addressLocal",
        "rowIndex",
        "columnIndex",
        "rowCount",
        "columnCount",
        "cellCount",
        "values",
        "text",
        "formulas",
        "numberFormat",
        "valueTypes",
    ]
    return {key: data.get(key) for key in keys if key in data}


def _column_name(index: int) -> str:
    name = ""
    while index:
        index, rem = divmod(index - 1, 26)
        name = chr(65 + rem) + name
    return name


def _reject_unbounded_write(address: str) -> None:
    parts = address.split(":")
    if any(part.isalpha() or part.isdigit() for part in parts):
        raise ValueError("Use a bounded range for writes, such as A1:B20, not A:B or 2:2.")
