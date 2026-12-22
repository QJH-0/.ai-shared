# Excel Graph API guide

Use this guide for supported `.xlsx` workbooks in the signed-in user's OneDrive,
including compatible personal OneDrive accounts. SharePoint site targeting and
group-drive discovery are disabled because no `Sites.*` permission is configured.

## Native-first policy

Prefer Microsoft Graph Excel workbook APIs for simple workbook edits:

- Read or write exact cells, rows, columns, and rectangular ranges.
- Update formulas or number formats for a known range.
- Make repeated small edits in a persistent workbook session.
- Let Excel Online recalculate formulas in the SaaS workbook.

Use the file round-trip fallback only when the task is not a straightforward
range/table operation:

1. `m365 files download ...`
2. Edit locally with a library such as openpyxl, pandas, or LibreOffice.
3. Validate formulas and workbook structure locally.
4. `m365 files upload --conflict replace ...`

See `../docs/office-local-roundtrip.md` for the shared local artifact policy.

Fallback examples: complex reshaping across many sheets, chart/pivot/macro work,
advanced styling, unsupported workbook formats, large transformations where local
validation is safer, or API limitations/errors that make a direct range patch
unreliable.

## Requirements and constraints

- Supported files: Office Open XML workbooks such as `.xlsx`.
- Unsupported: legacy `.xls` for Excel REST APIs.
- Supported storage: compatible work/school or personal OneDrive.
- Least-privileged delegated permission for writes: `Files.ReadWrite`.
- Application permissions are not supported by these Excel workbook APIs.
- The user session is delegated; never use a client secret.

## Addressing a workbook

The CLI resolves OneDrive or an explicit drive target the same way as
`m365 files`:

```bash
m365.sh excel worksheets --path "Reports/Q2.xlsx"
m365.sh excel worksheets --drive-id <DRIVE_ID> --id <ITEM_ID>
```

Underlying Graph item shapes include:

```http
/me/drive/root:/Reports/Q2.xlsx:/workbook
/me/drive/items/{item-id}/workbook
/drives/{drive-id}/items/{item-id}/workbook
/sites/{site-id}/drive/root:/Shared Documents/Q2.xlsx:/workbook
```

## Worksheets

List worksheets before editing when the sheet name is unknown:

```http
GET /me/drive/items/{item-id}/workbook/worksheets
```

The response includes worksheet `id`, `name`, `position`, and `visibility`.

CLI:

```bash
m365.sh excel worksheets --path "Reports/Q2.xlsx"
```

## Range reads

Read values by A1-style address:

```http
GET /me/drive/items/{item-id}/workbook/worksheets('Sheet1')/range(address='A1:F20')
```

CLI:

```bash
m365.sh excel read --path "Reports/Q2.xlsx" --sheet "Sheet1" --address "A1:F20"
m365.sh excel read --path "Reports/Q2.xlsx" --sheet "Sheet1" --row 6 --column 6
```

Returned fields include `address`, `rowCount`, `columnCount`, `values`, `text`,
`formulas`, `numberFormat`, and `valueTypes` when Graph returns them.

## Range writes

Patch values by A1-style address:

```http
PATCH /me/drive/items/{item-id}/workbook/worksheets('Sheet1')/range(address='F6:F13')
Content-Type: application/json

{
  "values": [[0.10], [0.10], [0.17], [0.05], [0.13], [0.15], [0.05], [0.17]]
}
```

CLI:

```bash
m365.sh excel write --path "Reports/Q2.xlsx" --sheet "Sheet1" \
  --address "F6:F13" --values '[[0.10],[0.10],[0.17],[0.05],[0.13],[0.15],[0.05],[0.17]]'
```

For one cell, row/column coordinates are often simpler:

```bash
m365.sh excel write --path "Reports/Q2.xlsx" --sheet "Sheet1" \
  --row 6 --column 6 --value 0.10
```

`--values`, `--formulas`, and `--number-format` accept JSON arrays. Use `null`
inside two-dimensional arrays to leave specific cells unchanged. Use an empty
string `""` to clear a cell value. Do not send an entire property as `null`.

Unbounded ranges such as `A:B` or `2:2` can be read in limited scenarios, but do
not use them for cell-level writes. Write bounded ranges such as `A1:B20`.

## Sessions

For repeated operations on the same workbook, create a persistent session and
reuse the returned id:

```http
POST /me/drive/items/{item-id}/workbook/createSession

{ "persistChanges": true }
```

```bash
m365.sh excel session --path "Reports/Q2.xlsx" --persist
m365.sh excel write --path "Reports/Q2.xlsx" --sheet "Sheet1" --address "B2" \
  --value "Approved" --session-id <SESSION_ID>
```

Persistent sessions save changes and typically expire after a few minutes of
inactivity. If no session id is supplied, Graph still persists the single request,
but repeated calls are less efficient.
