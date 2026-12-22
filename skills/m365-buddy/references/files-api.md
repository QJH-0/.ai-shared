# OneDrive — Graph endpoints behind `m365 files`

Base: `https://graph.microsoft.com/v1.0`, `Authorization: Bearer <token>`.
Delegated calls use `/me/...`. This reference maps each enabled CLI subcommand to
the Graph call it makes. The arbitrary `raw` passthrough is disabled.

## Choosing the drive (target)
| CLI flags | Graph base | Meaning |
|---|---|---|
| (none) | `/me/drive` | The user's OneDrive (default) |
| `--site host:/sites/x` | disabled | Requires a `Sites.*` permission, which is not configured |
| `--drive-id <id>` | `/drives/{id}` | An explicit drive identifier when the token already has access |

SharePoint site resolution and library discovery are disabled because the
provider-approved scope set contains no `Sites.Read.All` or `Sites.ReadWrite.All`.

## Addressing an item
- By path: `{base}/root:/Folder/Sub/file.txt:` (root = `{base}/root`)
- By id:   `{base}/items/{item-id}`

## Picker-first file resolution

`m365 files pick` is not a Graph search endpoint. It starts a local loopback
browser host, launches Microsoft File Picker v8 at
`{baseUrl}/_layouts/15/FilePicker.aspx`, handles picker messages, and returns
the user-selected `driveId` + `itemId` metadata. Use it first when the user asks
the assistant to find a specific file but has not provided an exact path or id.
See `references/files-picker.md`.

## Subcommand → endpoint
| Subcommand | Method + endpoint |
|---|---|
| `pick` | disabled; File Picker requires a SharePoint resource scope outside the approved Graph list |
| `output ensure` | Ensure OneDrive root folder `/Tencent Buddy File/` exists (`GET /me/drive/root:/Tencent Buddy File:` then `POST /me/drive/root/children` if missing) |
| `output upload` | Upload a newly generated local file to `/Tencent Buddy File/` (`PUT /me/drive/root:/Tencent Buddy File/name:/content` or upload session) |
| `list` | `GET {item}/children` (paged via `@odata.nextLink`) |
| `stat` | `GET {item}` |
| `mkdir` | `POST {parent}/children` body `{name, folder:{}, conflictBehavior}` |
| `upload` (≤4 MiB) | `PUT {base}/root:/path:/content` |
| `upload` (>4 MiB) | `POST .../createUploadSession` then chunked `PUT uploadUrl` |
| `download` | `GET {item}/content` (302 → storage URL, streamed to disk) |
| `delete` | `DELETE {item}` |
| `rename` | `PATCH {item}` body `{name}` |
| `move` | `PATCH {item}` body `{parentReference:{id}, name?}` |
| `copy` | `POST {item}/copy` → 202 + `Location` monitor URL (async) |
| `share` | `POST {item}/createLink` body `{type, scope}` |
| `search` | `GET {base}/root/search(q='...')` |
| `recent` | `GET /me/drive/recent` |
| `shared-with-me` | `GET /me/drive/sharedWithMe` |
| `sites` | disabled (requires `Sites.Read.All`) |
| `drives` | disabled (requires `Sites.Read.All`) |
| `raw` | disabled to prevent requesting an unapproved permission |

## Notes & limits
- Sharing link `scope`: `organization` (tenant-internal) vs `anonymous`
  (external — many tenants disable this; expect a 403 if so).
- Large uploads: chunks must be multiples of 320 KiB; the skill uses 10 MiB.
- Copy is asynchronous — poll the returned `monitorUrl` to know when it's done.
- 429/5xx are retried automatically honouring `Retry-After`.
- For anything not wrapped here, add a dedicated reviewed command and an
  allow-listed scope before exposing another Graph endpoint.
